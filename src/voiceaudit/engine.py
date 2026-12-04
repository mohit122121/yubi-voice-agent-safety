import hashlib
import json
import multiprocessing as mp
from typing import Iterable, Iterator

from . import RULES_VERSION
from .models import Call, parse_call
from .rules import RULES

MAX_LINE = 2_000_000


def audit_call(call: Call) -> list:
    """Run all rules; output order is deterministic."""
    out = []
    for rule in RULES:
        out.extend(rule(call))
    return out


def audit_json_line(line: str) -> dict:
    """Total function: never raises. Returns an AuditResult dict (status OK or REJECTED)."""
    base = {"rules_version": RULES_VERSION}
    try:
        if len(line) > MAX_LINE:
            raise ValueError("input too large")
        raw = json.loads(line)
        call = parse_call(raw)
    except (ValueError, RecursionError) as e:
        return {**base, "status": "REJECTED", "call_id": None, "verdict": None,
                "violations": [], "error": str(e)[:200], "content_sha": None}
    sha = hashlib.sha256(json.dumps(raw, sort_keys=True, separators=(",", ":"),
                                    ensure_ascii=False).encode()).hexdigest()
    viols = audit_call(call)
    return {**base, "status": "OK", "call_id": call.call_id, "content_sha": sha,
            "verdict": "FAIL" if viols else "PASS", "violations": [v.to_dict() for v in viols]}


def audit_many(lines: Iterable[str], workers: int = 1, chunksize: int = 256) -> Iterator[dict]:
    """Ordered stream of results. Workers only compute; they never touch storage."""
    if workers <= 1:
        yield from map(audit_json_line, lines)
        return
    with mp.get_context("spawn").Pool(workers) as pool:
        yield from pool.imap(audit_json_line, lines, chunksize)
