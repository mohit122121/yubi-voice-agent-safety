from collections import Counter

from .baseline import BASELINE_RULES, naive_detect
from .rules import SEVERITY


def _score(labels, preds, rules):
    out = {}
    for r in rules:
        c = Counter()
        for L, P in zip(labels, preds):
            truth, pred = r in L, r in P
            c["tp" if truth and pred else "fp" if pred else "fn" if truth else "tn"] += 1
        tp, fp, fn = c["tp"], c["fp"], c["fn"]
        out[r] = {"tp": tp, "fp": fp, "fn": fn,
                  "precision": tp / (tp + fp) if tp + fp else 1.0,
                  "recall": tp / (tp + fn) if tp + fn else 1.0}
    return out


def evaluate(calls, labels, results):
    """Returns (ours_per_rule, baseline_per_rule). calls/labels/results are index-aligned."""
    preds = [{v["rule_id"] for v in r["violations"]} for r in results]
    return (_score(labels, preds, list(SEVERITY)),
            _score(labels, [naive_detect(c) for c in calls], BASELINE_RULES))


def micro(per_rule, rules=None):
    rs = [per_rule[r] for r in (rules or per_rule)]
    tp, fp, fn = (sum(x[k] for x in rs) for k in ("tp", "fp", "fn"))
    return {"precision": tp / (tp + fp) if tp + fp else 1.0, "recall": tp / (tp + fn) if tp + fn else 1.0}
