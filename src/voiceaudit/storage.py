import logging
import sqlite3
import threading
import time

log = logging.getLogger("voiceaudit.storage")

SCHEMA = """
CREATE TABLE IF NOT EXISTS audits(
  call_id TEXT PRIMARY KEY, content_sha TEXT NOT NULL,
  verdict TEXT NOT NULL CHECK(verdict IN ('PASS','FAIL')),
  violation_count INTEGER NOT NULL, rules_version TEXT NOT NULL, audited_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS violations(
  call_id TEXT NOT NULL REFERENCES audits(call_id), rule_id TEXT NOT NULL,
  severity TEXT NOT NULL, turn_idx INTEGER NOT NULL, evidence TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_viol_rule ON violations(rule_id);
"""


class Store:
    """SQLite store. PRIMARY KEY(call_id) + INSERT OR IGNORE inside one transaction
    gives exactly-once audit persistence even across threads/processes."""

    def __init__(self, path: str):
        self._conn = sqlite3.connect(path, timeout=30, check_same_thread=False, isolation_level=None)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._conn.executescript(SCHEMA)
        self._lock = threading.Lock()

    def record_many(self, results) -> list:
        """Returns per-result status: 'new' | 'duplicate' | 'conflict' | 'skipped' (rejected)."""
        statuses = []
        with self._lock:
            c = self._conn
            c.execute("BEGIN IMMEDIATE")
            try:
                for r in results:
                    if r["status"] != "OK":
                        statuses.append("skipped")
                        continue
                    cur = c.execute("INSERT OR IGNORE INTO audits VALUES(?,?,?,?,?,?)",
                                    (r["call_id"], r["content_sha"], r["verdict"], len(r["violations"]),
                                     r["rules_version"], time.time()))
                    if cur.rowcount == 1:
                        c.executemany("INSERT INTO violations VALUES(?,?,?,?,?)",
                                      [(r["call_id"], v["rule_id"], v["severity"], v["turn_idx"], v["evidence"])
                                       for v in r["violations"]])
                        statuses.append("new")
                    else:
                        sha = c.execute("SELECT content_sha FROM audits WHERE call_id=?", (r["call_id"],)).fetchone()[0]
                        if sha == r["content_sha"]:
                            statuses.append("duplicate")
                        else:
                            log.warning("conflicting payload for call_id=%s; first audit kept", r["call_id"])
                            statuses.append("conflict")
                c.execute("COMMIT")
            except BaseException:
                c.execute("ROLLBACK")
                raise
        return statuses

    def stats(self) -> dict:
        with self._lock:
            c = self._conn
            total, fails = c.execute("SELECT COUNT(*), COALESCE(SUM(verdict='FAIL'),0) FROM audits").fetchone()
            by_rule = dict(c.execute("SELECT rule_id, COUNT(DISTINCT call_id) FROM violations GROUP BY rule_id"))
        return {"audited_calls": total, "failed_calls": fails, "calls_by_rule": by_rule}

    def close(self):
        self._conn.close()
