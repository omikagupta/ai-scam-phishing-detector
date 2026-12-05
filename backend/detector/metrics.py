"""Per-process operational counters and cumulative latency buckets."""

from collections import Counter, defaultdict

BUCKETS_MS = (5, 10, 25, 50, 100, 250, 500, 1000, 2500, 5000)
SPECIAL_STATUS = {401, 403, 429, 503, 504}


class Metrics:
    def __init__(self):
        self.requests = Counter()
        self.latency = defaultdict(Counter)
        self.database_ready = None

    def observe(self, route, status, duration):
        bucket_status = str(status) if status in SPECIAL_STATUS else f"{status // 100}xx"
        self.requests[(route, bucket_status)] += 1
        buckets = self.latency[route]
        for ceiling in BUCKETS_MS:
            if duration <= ceiling:
                buckets[ceiling] += 1
        buckets["+Inf"] += 1

    def snapshot(self):
        return {
            "database_ready": self.database_ready,
            "latency_unit": "milliseconds",
            "requests": [
                {"route": route, "status": status, "count": count}
                for (route, status), count in sorted(self.requests.items())
            ],
            "latency_buckets": {
                route: {str(ceiling): counts[ceiling] for ceiling in (*BUCKETS_MS, "+Inf")}
                for route, counts in sorted(self.latency.items())
            },
        }
