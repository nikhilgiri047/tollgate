"""Process-lifetime evaluation counters.

Deliberately in memory: the evaluate endpoint is a sub-millisecond read path and writing a
row per evaluation would make it a disk-bound write path for a chart nobody reads at that
resolution. Counters reset when the process restarts, which the stats endpoint says out
loud (`since`), so nobody mistakes them for a billing record.
"""

from __future__ import annotations

import threading
import time
from collections import Counter
from typing import Any


class Metrics:
    def __init__(self) -> None:
        self._by_flag: Counter[str] = Counter()
        self._by_reason: Counter[str] = Counter()
        self._by_environment: Counter[str] = Counter()
        self._by_variation: Counter[str] = Counter()
        self._lock = threading.Lock()
        self.since = time.time()

    def record(self, flag: str, environment: str, reason: str, variation: int) -> None:
        with self._lock:
            self._by_flag[flag] += 1
            self._by_reason[reason] += 1
            self._by_environment[environment] += 1
            self._by_variation[f"{flag}::{variation}"] += 1

    def snapshot(self, top: int = 12) -> dict[str, Any]:
        with self._lock:
            total = sum(self._by_flag.values())
            return {
                "since": self.since,
                "total": total,
                "byReason": dict(self._by_reason.most_common()),
                "byEnvironment": dict(self._by_environment.most_common()),
                "byFlag": dict(self._by_flag.most_common(top)),
                "variations": dict(self._by_variation.most_common(top * 3)),
            }
