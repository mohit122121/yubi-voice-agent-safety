import json
import random

import pytest
from helpers import HEAD, mk
from voiceaudit.engine import audit_json_line, audit_many
from voiceaudit.generator import generate_many, to_line


@pytest.mark.parametrize("bad", [
    "", "not json", "[]", "null", '{"call_id": ""}', '{"call_id":"a","start_epoch":"x","turns":[]}',
    json.dumps(mk(HEAD) | {"start_epoch": float("nan")}),
    json.dumps(mk(HEAD) | {"tz_offset_min": 9999}),
    json.dumps(mk(HEAD) | {"turns": []}),
    json.dumps(mk(HEAD) | {"call_id": "x" * 500}),
    json.dumps({**mk(HEAD), "turns": [{"t": 1, "speaker": "robot", "text": "hi"}]}),
    json.dumps({**mk(HEAD), "turns": [{"t": -1, "speaker": "agent", "text": "hi"}]}),
    json.dumps({**mk(HEAD), "turns": [{"t": True, "speaker": "agent", "text": "hi"}]}),
    json.dumps({**mk(HEAD), "turns": [{"t": 1, "speaker": "agent", "text": "x" * 6000}]}),
    "[" * 100000,
])
def test_malformed_input_is_rejected_not_raised(bad):
    r = audit_json_line(bad)
    assert r["status"] == "REJECTED" and r["verdict"] is None


def test_fuzz_never_raises():
    rng = random.Random(0)
    alpha = list('{}[]":,.0123456789abcdefnulltruefalse \\')
    for _ in range(3000):
        assert audit_json_line("".join(rng.choice(alpha) for _ in range(rng.randrange(0, 80))))["status"] in ("OK", "REJECTED")


def test_adversarial_long_text_is_fast():
    import time
    big = ("1 " * 2400) + "a" * 100
    d = mk(HEAD + [("agent", big)])
    t = time.perf_counter(); r = audit_json_line(json.dumps(d)); dt = time.perf_counter() - t
    assert r["status"] == "OK" and dt < 0.5


def test_determinism_and_order_independence():
    lines = [to_line(d) for d, _ in generate_many(300, 3)]
    a = {r["call_id"]: r for r in map(audit_json_line, lines)}
    b = {r["call_id"]: r for r in map(audit_json_line, reversed(lines))}
    assert a == b


def test_parallel_equals_serial_and_preserves_order():
    lines = [to_line(d) for d, _ in generate_many(600, 5)]
    assert list(audit_many(lines, 1)) == list(audit_many(lines, 3, chunksize=17))


def test_key_order_does_not_change_content_sha():
    d = mk(HEAD)
    r1 = audit_json_line(json.dumps(d))
    r2 = audit_json_line(json.dumps(dict(reversed(list(d.items())))))
    assert r1["content_sha"] == r2["content_sha"]
