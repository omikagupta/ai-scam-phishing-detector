# Controlled local HTTP measurements

Measured on Windows 11 26H2 build 26300, Intel Core Ultra 5 225U, 14 logical processors visible to Windows, Python 3.12.10. The client and a single native Uvicorn worker shared the machine. No Docker quota, gateway, TLS, WAN, persistent connections, or production workloads were involved. Each request opened a new loopback connection.

Five trials at each concurrency sent 24 POSTs per trial, alternating an approximately 900-character synthetic message and a reserved-domain URL. Each trial started a fresh local worker and waited for readiness before timing. This keeps the real 30-per-minute peer limiter intact and measures bursts below its quota. Throughput excludes startup and readiness. The table pools 120 request durations per level and uses nearest-rank p95/p99.

| Concurrency | Requests | Requests/s | p50 ms | p95 ms | p99 ms | Error rate |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 120 | 111.39 | 4.82 | 27.80 | 30.61 | 0% |
| 4 | 120 | 290.64 | 11.00 | 25.99 | 31.59 | 0% |
| 8 | 120 | 352.43 | 18.07 | 28.20 | 31.95 | 0% |
| 16 | 120 | 335.99 | 24.22 | 42.88 | 45.38 | 0% |

These are short loopback bursts. The measured requests/s do not describe sustained capacity or availability under attack. The drop at concurrency 16 was observed in this run. Production capacity will depend on the actual CPU allocation, ingress limits and client mix.

From the backend directory, run:

```sh
uv run --locked python ../scripts/benchmark.py --trials 5
```

If the project directory is absent from Python's import path, set `PYTHONPATH` to the absolute backend directory before running the script. It temporarily binds local port 18080. [Raw measurements](local-benchmark.json).
