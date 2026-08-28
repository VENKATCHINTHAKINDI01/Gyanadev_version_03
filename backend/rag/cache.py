"""
rag/cache.py — Tiny in-process TTL cache for repeated guru answers.

Exact-match only (normalized question text), not semantic — this is meant to
catch literal FAQ-style repeats ("Who is Arjuna?") which the Phase 2 audit
found are common for a children's product, not to fuzzy-match paraphrases.
No Redis is configured for this project, so this trades cross-process/
multi-worker sharing for zero new infra; fine for the current single-process
deployment (see PROGRESS.md Phase 2 note if that ever changes).
"""
from __future__ import annotations
import time
from collections import OrderedDict
from typing import Any


class TTLCache:
    def __init__(self, ttl_seconds: float = 1800.0, max_size: int = 500):
        self.ttl = ttl_seconds
        self.max_size = max_size
        self._store: "OrderedDict[str, tuple[float, Any]]" = OrderedDict()

    def get(self, key: str) -> Any | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        ts, value = entry
        if time.time() - ts > self.ttl:
            del self._store[key]
            return None
        self._store.move_to_end(key)
        return value

    def set(self, key: str, value: Any) -> None:
        self._store[key] = (time.time(), value)
        self._store.move_to_end(key)
        while len(self._store) > self.max_size:
            self._store.popitem(last=False)

    def delete(self, key: str) -> None:
        self._store.pop(key, None)
