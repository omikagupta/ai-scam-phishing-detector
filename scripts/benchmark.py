"""Measure sequential and concurrent HTTP requests against fresh loopback API instances."""

import argparse
import concurrent.futures
import http.client
import json
import math
import platform
import statistics
import subprocess
import sys
import time

PORT = 18080
REQUESTS = 24
CASES = (
    ("/api/v1/analyze/text", {"text": "Final warning: verify your account. " * 25}),
    ("/api/v1/analyze/url", {"url": "http://support.example@billing.example:8080/"}),
)


def request(index):
    route, payload = CASES[index % len(CASES)]
    started = time.perf_counter()
    conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=8)
    try:
        conn.request("POST", route, json.dumps(payload), {"Content-Type": "application/json"})
        response = conn.getresponse()
        status = response.status
        loaded = json.loads(response.read())
        if status == 200 and loaded.get("risk_band") != "high":
            status = "unexpected_result"
    except (OSError, ValueError, http.client.HTTPException):
        status = "client_error"
    finally:
        conn.close()
    return (time.perf_counter() - started) * 1000, status


def ready(process):
    for _ in range(100):
        if process.poll() is not None:
            raise RuntimeError("Benchmark API process exited during startup.")
        conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=1)
        try:
            conn.request("GET", "/health/ready")
            if conn.getresponse().status == 200:
                return
        except OSError:
            pass
        finally:
            conn.close()
        time.sleep(0.05)
    raise RuntimeError("Benchmark API did not become ready.")


def trial(concurrency):
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "detector.api:app", "--host", "127.0.0.1",
         "--port", str(PORT), "--no-access-log", "--no-proxy-headers", "--log-level", "warning"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        ready(process)
        with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
            start = time.perf_counter()
            values = list(pool.map(request, range(REQUESTS)))
            elapsed = time.perf_counter() - start
        return values, elapsed
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def percentile(values, quantile):
    return values[math.ceil(len(values) * quantile) - 1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=5)
    args = parser.parse_args()
    if not 1 <= args.trials <= 20:
        parser.error("Use between one and twenty trials.")
    results = []
    for concurrency in (1, 4, 8, 16):
        times, statuses, duration = [], {}, 0
        for _ in range(args.trials):
            values, elapsed = trial(concurrency)
            duration += elapsed
            for latency, status in values:
                times.append(latency)
                statuses[str(status)] = statuses.get(str(status), 0) + 1
        times.sort()
        successes = statuses.get("200", 0)
        results.append({
            "concurrency": concurrency, "requests": len(times), "status_counts": statuses,
            "requests_per_second": round(len(times) / duration, 2),
            "successful_requests_per_second": round(successes / duration, 2),
            "error_rate": round(1 - successes / len(times), 4),
            "p50_ms": round(statistics.median(times), 2),
            "p95_ms": round(percentile(times, .95), 2),
            "p99_ms": round(percentile(times, .99), 2),
        })
    print(json.dumps({
        "platform": platform.platform(), "python": platform.python_version(),
        "trials": args.trials, "requests_per_trial": REQUESTS, "results": results,
    }, indent=2))


if __name__ == "__main__":
    main()
