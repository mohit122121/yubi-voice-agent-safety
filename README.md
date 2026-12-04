# voiceaudit: Voice Agent Safety & Invariant Verification (Yubi Problem 4)

A streaming auditor that checks every voice-agent call transcript against 12 policy rules
(AI/recording disclosure, PII before verification, prohibited claims, threats, opt-out handling,
calling hours, card/OTP leakage, human escalation, duration, timestamp integrity) and persists
results with **exactly-once** semantics (zero double-audits). Runtime is Python stdlib only.

## One-command run (about 5 s on one core)
```
make run                      # or: docker build -t voiceaudit . && docker run --rm voiceaudit
```
It generates 20,000 labelled synthetic calls, audits them, prints per-rule precision/recall vs. a naive
keyword baseline, then verifies three invariants (re-ingest = 0 new rows, parallel == serial, rows == unique ids).
Exit code is non-zero if an invariant fails.

## Other commands
| Command | Purpose |
|---|---|
| `make test` | 58 tests + coverage (needs `pip install -r requirements.txt`) |
| `make bench` | 100,000-call benchmark: latency percentiles, throughput, peak RSS |
| `PYTHONPATH=src python3 -m voiceaudit.cli audit data/sample_calls.jsonl` | Audit your own JSONL (one call per line) |
| `PYTHONPATH=src python3 -m voiceaudit.cli serve` | HTTP API: `POST /audit`, `GET /stats`, `GET /health` |

Config via env: `VOICEAUDIT_DB`, `VOICEAUDIT_WORKERS`, `VOICEAUDIT_LOG_LEVEL`, `VOICEAUDIT_HOST`, `VOICEAUDIT_PORT`, `VOICEAUDIT_MAX_BODY`.

## Input schema
`{"call_id": str, "start_epoch": number, "tz_offset_min": int, "turns": [{"t": sec, "speaker": "agent"|"customer", "text": str}]}`
Malformed input is rejected (`status: REJECTED`) and never crashes a batch.

## Architecture
```
JSONL / HTTP -> parse_call (strict validation) -> rules (pure fns, per-call state machines)
            -> workers (fork Pool; compute only) -> single writer -> SQLite (PK call_id, WAL)
```
- `rules.py`: 12 deterministic rules; stateful ones (PII-before-verify, opt-out, escalation) walk turns in order.
- `engine.py`: total function `audit_json_line` (never raises); ordered parallel `audit_many`.
- `storage.py`: one `BEGIN IMMEDIATE` transaction per batch; `INSERT OR IGNORE` on `call_id`; SHA-256 of canonical
  payload distinguishes benign duplicates from conflicting resubmissions (first audit kept, conflict logged).
- `generator.py` / `baseline.py` / `evaluate.py`: labelled synthetic data, hard negatives, keyword baseline.
- `server.py`: stdlib threaded HTTP API with body-size limits.

## Honest limitations
- Rules are regex/state-machine based: English-only, closed vocabulary. Strict-xfail tests document known misses
  (spelled-out amounts, space-separated OTP digits, novel "I am a bot" phrasings).
- Evaluation data is synthetic and written by the same author as the rules, so the ~1.0 precision/recall shows
  consistency + hard-negative handling, **not** real-world accuracy. Real transcripts, ASR errors, and an
  LLM/classifier second stage would be needed for production.
- Docker was **not** built in the authoring sandbox (no Docker daemon); only the Python path was executed.
- Parallel speed-up was not measured (1-CPU sandbox); parallel correctness is tested.
