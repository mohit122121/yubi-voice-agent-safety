import logging
from collections import Counter
from typing import Iterable

from .engine import audit_many
from .storage import Store

log = logging.getLogger("voiceaudit.pipeline")


def ingest(lines: Iterable[str], store: Store, workers: int = 1, batch: int = 1000, collect: bool = False):
    """Audit + persist. Returns (stats Counter, results list or None).
    Single writer (this process) => no write contention; duplicates are dropped by the store."""
    stats, kept, buf = Counter(), ([] if collect else None), []

    def flush():
        for r, s in zip(buf, store.record_many(buf)):
            stats[s] += 1
            if s == "new":
                stats[r["verdict"].lower()] += 1
        buf.clear()

    for r in audit_many(lines, workers):
        if kept is not None:
            kept.append(r)
        buf.append(r)
        if len(buf) >= batch:
            flush()
    flush()
    log.info("ingest done: %s", dict(stats))
    return stats, kept
