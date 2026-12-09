"""Fail-closed proxy configuration and lifecycle for the anonymous image."""

import ipaddress
import os
import signal
import subprocess
import sys
import time
from pathlib import Path


def ingress_config(value):
    if not value or len(value) > 4096:
        raise ValueError("Explicit verified proxy CIDRs are required.")
    networks = [
        ipaddress.ip_network(item.strip(), strict=True) for item in value.split(",")
    ]
    if any(net.prefixlen == 0 for net in networks):
        raise ValueError("A catch-all proxy CIDR is forbidden.")
    entries = "\n".join(f"    {network} 1;" for network in networks)
    trusted = "\n".join(f"set_real_ip_from {network};" for network in networks)
    return (
        f"{trusted}\nreal_ip_header X-Forwarded-For;\nreal_ip_recursive on;\n"
        f"geo $realip_remote_addr $trusted_socket {{ default 0;\n{entries}\n}}\n"
        f"geo $remote_addr $resolved_proxy {{ default 0;\n{entries}\n}}\n"
    )


def main():
    try:
        config = ingress_config(os.getenv("SIGNAL_TRUSTED_PROXY_CIDRS"))
        Path("/tmp/signal-ingress.conf").write_text(config, encoding="ascii")
    except (ValueError, OSError):
        sys.exit("Demo ingress configuration is missing or invalid.")

    processes = []
    stopping = False

    def stop(*_):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        env = dict(
            os.environ,
            SIGNAL_PUBLIC_DEMO="1",
            ACCOUNT_ORIGIN="http://127.0.0.1:8080",
            CORS_ORIGINS="",
        )
        processes.append(
            subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "detector.api:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "8000",
                    "--no-access-log",
                    "--proxy-headers",
                    "--forwarded-allow-ips",
                    "127.0.0.1",
                    "--limit-concurrency",
                    "64",
                    "--timeout-keep-alive",
                    "5",
                    "--timeout-graceful-shutdown",
                    "8",
                ],
                env=env,
            )
        )
        processes.append(
            subprocess.Popen(
                [
                    "nginx",
                    "-c",
                    "/app/nginx.conf",
                    "-g",
                    "daemon off;",
                ]
            )
        )
        while not stopping and all(process.poll() is None for process in processes):
            time.sleep(0.1)
        return 0 if stopping else 1
    finally:
        for process, sig in zip(
            processes, (signal.SIGTERM, signal.SIGQUIT), strict=False
        ):
            if process.poll() is None:
                process.send_signal(sig)
        deadline = time.monotonic() + 10
        for process in processes:
            try:
                process.wait(timeout=max(0, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    sys.exit(main())
