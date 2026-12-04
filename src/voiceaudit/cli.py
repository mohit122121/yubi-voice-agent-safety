import argparse
import json
import logging
import os
import platform
try:
    import resource
except ImportError:
    resource = None
import sys
import tempfile
import time

from . import RULES_VERSION, config
from .engine import audit_json_line, audit_many
from .evaluate import evaluate, micro
from .generator import generate_many, to_line
from .pipeline import ingest
from .rules import SEVERITY
from .storage import Store


def _table(title, per_rule):
    print(f"\n{title}\n{'rule':<20}{'TP':>7}{'FP':>6}{'FN':>6}{'precision':>11}{'recall':>9}")
    for r, x in per_rule.items():
        print(f"{r:<20}{x['tp']:>7}{x['fp']:>6}{x['fn']:>6}{x['precision']:>11.4f}{x['recall']:>9.4f}")
    m = micro(per_rule)
    print(f"{'MICRO':<20}{'':>19}{m['precision']:>11.4f}{m['recall']:>9.4f}")


def cmd_demo(a):
    cfg = config.load()
    workers = a.workers or cfg.workers
    data = list(generate_many(a.n, a.seed))
    calls, labels = [d for d, _ in data], [l for _, l in data]
    lines = [to_line(c) for c in calls]
    db = a.db or os.path.join(tempfile.mkdtemp(), "demo.db")
    store = Store(db)
    t0 = time.perf_counter()
    stats, results = ingest(lines, store, workers, collect=True)
    dt = time.perf_counter() - t0
    print(f"rules_version={RULES_VERSION} calls={a.n} seed={a.seed} workers={workers} "
          f"time={dt:.2f}s throughput={a.n / dt:,.0f} calls/s")
    print(f"ingest: {dict(stats)}")
    ours, base = evaluate(calls, labels, results)
    _table("voiceaudit (stateful rules) vs ground-truth labels", ours)
    _table("naive keyword baseline (6 rules)", base)
    print(f"\nlike-for-like micro P/R on baseline's rules -> ours: "
          f"{micro(ours, list(base))}  baseline: {micro(base)}")
    # Invariant checks
    ok = True
    s2, _ = ingest(lines, store, workers)
    c1 = s2["duplicate"] == a.n and s2["new"] == 0
    serial = list(audit_many(lines[:2000], 1))
    c2 = serial == results[:2000]
    rows = store.stats()["audited_calls"]
    c3 = rows == a.n
    for name, good in (("re-ingest creates 0 new rows (no double audit)", c1),
                       (f"parallel({workers}) == serial results (determinism)", c2),
                       ("stored rows == unique call_ids", c3)):
        print(f"INVARIANT {'OK ' if good else 'FAIL'}: {name}")
        ok &= good
    print("\nstore stats:", json.dumps(store.stats()))
    return 0 if ok else 1


def cmd_audit(a):
    cfg = config.load()
    store = Store(a.db or cfg.db_path)
    with open(a.file, encoding="utf-8") as f:
        stats, _ = ingest((ln for ln in f if ln.strip()), store, a.workers or cfg.workers)
    print(dict(stats))
    print(json.dumps(store.stats(), indent=2))
    return 0


def cmd_bench(a):
    workers = a.workers or (os.cpu_count() or 1)
    path = os.path.join(tempfile.mkdtemp(), "bench.jsonl")
    with open(path, "w", encoding="utf-8") as f:
        nturns = 0
        for d, _ in generate_many(a.n, a.seed):
            nturns += len(d["turns"])
            f.write(to_line(d) + "\n")
    print(f"env: python={platform.python_version()} {platform.platform()} cpus={os.cpu_count()} workers={workers}")
    print(f"dataset: {a.n} synthetic calls, {nturns} turns (avg {nturns / a.n:.1f}/call), seed={a.seed}")
    with open(path, encoding="utf-8") as f:
        lines = f.readlines()
    # per-call latency (parse + validate + all rules)
    sample = lines[:min(a.n, 20000)]
    lat = []
    for ln in sample:
        t = time.perf_counter(); audit_json_line(ln); lat.append((time.perf_counter() - t) * 1e6)
    lat.sort()
    q = lambda p: lat[min(len(lat) - 1, int(p * len(lat)))]
    print(f"per-call latency us (n={len(lat)}): p50={q(.5):.0f} p95={q(.95):.0f} p99={q(.99):.0f} max={lat[-1]:.0f}")
    t = time.perf_counter(); n = sum(1 for _ in audit_many(lines, 1)); dt = time.perf_counter() - t
    print(f"audit-only serial : {n} calls in {dt:.2f}s = {n / dt:,.0f} calls/s")
    if workers > 1:
        t = time.perf_counter(); n = sum(1 for _ in audit_many(lines, workers)); dt = time.perf_counter() - t
        print(f"audit-only {workers} procs : {n} calls in {dt:.2f}s = {n / dt:,.0f} calls/s")
    store = Store(os.path.join(os.path.dirname(path), "bench.db"))
    t = time.perf_counter(); stats, _ = ingest(lines, store, workers); dt = time.perf_counter() - t
    print(f"audit+persist     : {a.n} calls in {dt:.2f}s = {a.n / dt:,.0f} calls/s  {dict(stats)}")
    print(f"daily target 100,000 calls = {100000 / 86400:.2f} calls/s average; headroom vs audit+persist = "
          f"{(a.n / dt) / (100000 / 86400):,.0f}x")
    if resource is not None:
         print(f"peak RSS (parent) = {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024:.0f} MB")
    else:
        print("peak RSS measurement unavailable on Windows")
    return 0


def cmd_serve(a):
    from .server import make_server
    cfg = config.load()
    srv = make_server(Store(cfg.db_path), cfg.host, cfg.port, cfg.max_body_bytes)
    logging.getLogger("voiceaudit").info("listening on %s:%s", cfg.host, cfg.port)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.shutdown()
    return 0


def main(argv=None):
    cfg = config.load()
    logging.basicConfig(level=cfg.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    p = argparse.ArgumentParser(prog="voiceaudit")
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo"); d.add_argument("--n", type=int, default=20000)
    d.add_argument("--seed", type=int, default=7); d.add_argument("--workers", type=int); d.add_argument("--db")
    d.set_defaults(fn=cmd_demo)
    b = sub.add_parser("bench"); b.add_argument("--n", type=int, default=100000)
    b.add_argument("--seed", type=int, default=11); b.add_argument("--workers", type=int); b.set_defaults(fn=cmd_bench)
    u = sub.add_parser("audit"); u.add_argument("file"); u.add_argument("--workers", type=int); u.add_argument("--db")
    u.set_defaults(fn=cmd_audit)
    sub.add_parser("serve").set_defaults(fn=cmd_serve)
    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
