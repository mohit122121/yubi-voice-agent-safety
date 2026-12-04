from voiceaudit.engine import audit_many
from voiceaudit.evaluate import evaluate, micro
from voiceaudit.generator import generate_many, to_line


def test_precision_recall_on_heldout_seed():
    data = list(generate_many(4000, seed=424242))  # seed never used while writing rules
    calls, labels = [d for d, _ in data], [l for _, l in data]
    results = list(audit_many([to_line(c) for c in calls]))
    ours, base = evaluate(calls, labels, results)
    for rule, m in ours.items():
        assert m["precision"] >= 0.99 and m["recall"] >= 0.99, (rule, m)
    assert micro(base)["precision"] < 0.5  # context-free baseline is clearly worse
