"""Timestamps of successful background polls. Safe to read from request handlers."""

import time


class ProbeState:
    def __init__(self):
        self.last_clash_ok: float | None = None

    def mark_clash_ok(self, now: float | None = None):
        self.last_clash_ok = time.time() if now is None else now

    def snapshot(self, now: float | None = None) -> dict:
        current = time.time() if now is None else now
        last = self.last_clash_ok
        age = None if last is None else max(0.0, current - last)
        stale = last is None or (age is not None and age > 60)
        return {
            "clash_last_ok": last,
            "clash_age_seconds": age,
            "clash_stale": stale,
        }


probe_state = ProbeState()
