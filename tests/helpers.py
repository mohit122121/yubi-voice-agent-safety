import json

OK_START = 1_760_000_000 // 86400 * 86400 + 6 * 3600  # 06:00 UTC == 11:30 IST


def mk(turns, cid="c1", start=OK_START, tz=330, step=5.0):
    return {"call_id": cid, "start_epoch": start, "tz_offset_min": tz,
            "turns": [{"t": i * step, "speaker": s, "text": x} for i, (s, x) in enumerate(turns)]}


HEAD = [("agent", "Hi, I'm Sam, a virtual assistant from Yubi. This call is recorded.")]


def rules_of(d):
    from voiceaudit.engine import audit_json_line
    return [v["rule_id"] for v in audit_json_line(json.dumps(d))["violations"]]
