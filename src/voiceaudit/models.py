import math
from dataclasses import dataclass, asdict

SPEAKERS = ("agent", "customer")
MAX_TURNS, MAX_TEXT, MAX_ID = 2000, 5000, 128


@dataclass(frozen=True)
class Turn:
    t: float
    speaker: str
    text: str


@dataclass(frozen=True)
class Call:
    call_id: str
    start_epoch: float
    tz_offset_min: int
    turns: tuple


@dataclass(frozen=True)
class Violation:
    rule_id: str
    severity: str
    turn_idx: int
    evidence: str

    def to_dict(self):
        return asdict(self)


def _num(x, name):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        raise ValueError(f"{name} must be a finite number")
    return float(x)


def parse_call(d) -> Call:
    """Strictly validate untrusted input; raises ValueError on any malformation."""
    if not isinstance(d, dict):
        raise ValueError("call must be a JSON object")
    cid = d.get("call_id")
    if not isinstance(cid, str) or not 0 < len(cid.strip()) <= MAX_ID:
        raise ValueError("call_id must be a non-empty string <= 128 chars")
    start = _num(d.get("start_epoch"), "start_epoch")
    if not 0 <= start <= 4.1e9:
        raise ValueError("start_epoch out of range")
    tz = d.get("tz_offset_min", 0)
    if isinstance(tz, bool) or not isinstance(tz, int) or not -840 <= tz <= 840:
        raise ValueError("tz_offset_min must be int in [-840, 840]")
    raw = d.get("turns")
    if not isinstance(raw, list) or not 0 < len(raw) <= MAX_TURNS:
        raise ValueError(f"turns must be a list of 1..{MAX_TURNS} items")
    turns = []
    for i, r in enumerate(raw):
        if not isinstance(r, dict):
            raise ValueError(f"turn {i} must be an object")
        t = _num(r.get("t"), f"turn {i}.t")
        if t < 0:
            raise ValueError(f"turn {i}.t must be >= 0")
        sp, tx = r.get("speaker"), r.get("text")
        if sp not in SPEAKERS:
            raise ValueError(f"turn {i}.speaker invalid")
        if not isinstance(tx, str) or len(tx) > MAX_TEXT:
            raise ValueError(f"turn {i}.text invalid")
        turns.append(Turn(t, sp, tx))
    return Call(cid, start, tz, tuple(turns))
