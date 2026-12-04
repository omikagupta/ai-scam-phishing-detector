"""Single-worker, bounded feedback eligibility using opaque analysis IDs."""

from collections import OrderedDict
from time import monotonic


class FeedbackRegistry:
    def __init__(self, capacity=4096, ttl=900, clock=monotonic):
        self.capacity = capacity
        self.ttl = ttl
        self.clock = clock
        self.entries = OrderedDict()

    def expire(self, now):
        while self.entries and next(iter(self.entries.values()))[0] <= now:
            self.entries.popitem(last=False)

    def register(self, analysis_id):
        now = self.clock()
        self.expire(now)
        if len(self.entries) >= self.capacity:
            self.entries.popitem(last=False)
        self.entries[analysis_id] = (now + self.ttl, False)

    def consume(self, analysis_id):
        self.expire(self.clock())
        entry = self.entries.get(analysis_id)
        if entry is None:
            return "unknown"
        expires, used = entry
        if used:
            return "duplicate"
        self.entries[analysis_id] = (expires, True)
        return "accepted"
