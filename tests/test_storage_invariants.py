import json
import random
import threading

from helpers import HEAD, mk
from voiceaudit.engine import audit_json_line
from voiceaudit.generator import generate_many, to_line
from voiceaudit.pipeline import ingest
from voiceaudit.storage import Store


def test_zero_double_audit_with_duplicates_shuffled_multiworker(tmp_path):
    lines = [to_line(d) for d, _ in generate_many(500, 9)]
    dup = lines * 3
    random.Random(1).shuffle(dup)
    store = Store(str(tmp_path / "a.db"))
    stats, _ = ingest(dup, store, workers=4, batch=77)
    assert stats["new"] == 500 and stats["duplicate"] == 1000
    assert store.stats()["audited_calls"] == 500


def test_concurrent_threads_same_call_id_exactly_one_row(tmp_path):
    path = str(tmp_path / "b.db")
    res = audit_json_line(json.dumps(mk(HEAD + [("agent", "Your OTP is 123456.")], cid="dup")))
    out, errs = [], []

    def work():
        try:
            out.append(Store(path).record_many([res])[0])
        except Exception as e:  # pragma: no cover
            errs.append(e)
    ts = [threading.Thread(target=work) for _ in range(32)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert not errs
    assert sorted(out).count("new") == 1 and out.count("duplicate") == 31
    s = Store(path).stats()
    assert s["audited_calls"] == 1 and s["calls_by_rule"]["OTP_ECHO"] == 1  # violations not duplicated


def test_conflicting_payload_keeps_first_and_reports(tmp_path):
    store = Store(str(tmp_path / "c.db"))
    a = audit_json_line(json.dumps(mk(HEAD, cid="z")))
    b = audit_json_line(json.dumps(mk(HEAD + [("agent", "You will be arrested.")], cid="z")))
    assert store.record_many([a]) == ["new"]
    assert store.record_many([b]) == ["conflict"]
    assert store.stats() == {"audited_calls": 1, "failed_calls": 0, "calls_by_rule": {}}


def test_rejected_inputs_are_skipped_and_batch_continues(tmp_path):
    store = Store(str(tmp_path / "d.db"))
    good = to_line(mk(HEAD, cid="g"))
    stats, _ = ingest(["garbage", good, "{}", good], store)
    assert stats["skipped"] == 2 and stats["new"] == 1 and stats["duplicate"] == 1


def test_failed_batch_rolls_back_atomically(tmp_path):
    store = Store(str(tmp_path / "e.db"))
    ok = audit_json_line(json.dumps(mk(HEAD, cid="r1")))
    bad = dict(ok, call_id="r2", verdict="MAYBE")  # violates CHECK constraint
    try:
        store.record_many([ok, bad])
        assert False, "expected IntegrityError"
    except Exception:
        pass
    assert store.stats()["audited_calls"] == 0
