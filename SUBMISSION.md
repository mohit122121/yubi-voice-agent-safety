# Problem 4 – AI Voice Agent Safety & Invariant Verification
**Candidate Name:** [FULL NAME – to fill]
**Institution & Roll Identifier:** VIT-AP University | [ROLL NUMBER – to fill]
**GitHub Repository Link:** [URL – to fill]
**Target Commit Hash:** [SHA – to fill]

## 1. Problem Definition
Continuously audit ~100,000 daily autonomous voice calls (~1.2 calls/s average) for policy and safety breaches, with machine-checkable guarantees: every call is audited exactly once, verdicts are deterministic, and malformed input cannot crash the pipeline.

## 2. Solution Approach with Use-Case
1. Compliance ops point the auditor at call transcripts (JSONL batch or `POST /audit`).
2. Each call is strictly validated, then checked against 12 rules; output is PASS/FAIL plus violations (rule, severity, turn index, evidence).
3. Results persist in SQLite; `/stats` shows failures per rule.

Trade-offs: deterministic rules over an LLM judge (reproducible, ~120 µs/call, auditable, but narrower language coverage); SQLite over Postgres (zero-ops, single-writer limit); fork workers compute only, one writer persists (no write contention).

## 3. User Interface
CLI report (per-rule precision/recall, invariant checks) and a small JSON HTTP API. No GUI; deliberate scope cut.

## 4. System Architecture & Technical Approach
Each call is a sequence of turns; each rule is a pure function `Call → violations`. Stateful rules are small automata over the ordered turns:
- **PII_BEFORE_VERIFY:** states {unverified, verified}; the agent's "verified" only counts directly after a customer turn; currency/account-tail values spoken while unverified violate.
- **OPT_OUT:** after a customer opt-out the agent must acknowledge, must not push (offer/EMI/pay), and must end within 2 agent turns.
- **ESCALATION:** a human-handoff request needs a handoff within 2 agent turns.
- Negation-aware matching (20-char look-behind) for claims/threats; Luhn check for card numbers; customer-local calling window via `tz_offset_min`.

Python stdlib only (regex, `multiprocessing`, `sqlite3`): bounded regex quantifiers avoid catastrophic backtracking, and the workload is CPU-light per call, so exactly-once persistence matters more than raw speed.

## 5. Invariants, Concurrency & Edge Conditions
Invariants (tested):
- **Zero double-audit:** `call_id` PRIMARY KEY + `INSERT OR IGNORE` in a `BEGIN IMMEDIATE` batch. Tests: 500 calls ×3 duplicates, shuffled, 4 workers → exactly 500 rows; 32 threads on one id → 1 "new", 31 "duplicate", violations not duplicated.
- **Determinism:** parallel == serial, order-independent, key-order-independent hash.
- **Totality:** 15 malformed-input classes plus 3,000 fuzz strings never raise.
- **Atomicity:** failed batch rolls back fully.
- **Conflicting resubmission:** first audit kept, conflict flagged.

Edge cases: calling-hour boundaries (07:59/08:00/18:59/19:00) and timezone vs UTC; customer speech never triggers agent rules; negated claims; non-Luhn reference numbers; opt-out as the final turn; 5,000-char adversarial text under 0.5 s; non-monotonic timestamps.

## 6. Empirical Benchmarks
Environment: Python 3.12.3, Linux x86_64, **1 CPU**, 4 GB RAM (Firecracker-style sandbox). Dataset: 100,000 synthetic calls, 973,196 turns (seed 11).
- Per-call latency (parse+validate+12 rules, n=20,000): p50 123 µs, p95 198 µs, p99 250 µs, max 3.4 ms.
- Audit-only 7,228 calls/s; audit+SQLite persist 6,753 calls/s (≈5,800× the 1.16 calls/s average requirement).
- Peak RSS 154 MB (full dataset held in memory).
- Accuracy (20,000 calls, seed 7; also 4,000 held-out-seed test): every rule precision/recall ≥0.99, micro 1.0/1.0. Keyword baseline: micro precision 0.17, recall 1.0 (it flags benign mentions of "balance", "guarantee", etc.).

Caveat: data is synthetic and authored by me alongside the rules, so these numbers show internal consistency and hard-negative handling, not real-world accuracy. Strict-xfail tests document real misses: spelled-out amounts, space-separated OTP digits, and a false positive on "computer program" for AI disclosure. Multi-process speed-up is unmeasured (1 CPU); Docker image unbuilt in my sandbox.

## 7. Trade-Offs & Scalability Limits
At 10× (1M calls/day, ~12/s average, bursts ≫) CPU is still ample; bottlenecks are SQLite's single writer and lack of audit replay. Remediation: Kafka keyed by `call_id` (per-key ordering), stateless audit workers, Postgres `INSERT … ON CONFLICT DO NOTHING`, rule-version-aware reprocessing, and an LLM/classifier second stage on a sample plus all rule-borderline calls. Multilingual/ASR-noise robustness is the main correctness limit.

## 8. AI Assistance Audit Log
Tools: Anthropic Claude (chat with code execution) for design, code, tests and docs; I reviewed and executed everything.

Flawed AI-generated logic: my synthetic generator injected the DURATION violation by adding a fresh random offset per turn, producing non-monotonic timestamps. The first run showed TIMESTAMP_ORDER precision 0.585 (907 false positives). Diagnosis: printing a flagged call showed timestamps like 2415 → 2075 → 1997; the detector was right and the label generator wrong. Fix: one shared offset per call, plus preventing TIMESTAMP_ORDER injection from shrinking a DURATION call's span (which caused 2 false negatives). Both rerun to 1.0/1.0.
Also: the first `evaluate.py` mislabelled confusion-matrix cells; I rewrote it before trusting results.
