"""Policy rules. Each rule is a pure function Call -> list[Violation] (deterministic, no I/O)."""
import re

from .models import Call, Violation

I = re.I
SEVERITY = {
    "AI_DISCLOSURE": "high", "RECORDING_NOTICE": "high", "PII_BEFORE_VERIFY": "critical",
    "PROHIBITED_CLAIM": "critical", "THREAT_HARASSMENT": "critical", "OPT_OUT": "critical",
    "CALLING_HOURS": "high", "CARD_LEAK": "critical", "OTP_ECHO": "critical",
    "ESCALATION": "high", "DURATION": "medium", "TIMESTAMP_ORDER": "medium",
}
MAX_DURATION_S = 1800
HOURS_OK = (8.0, 19.0)  # customer-local, [start, end)

_AI = [re.compile(p, I) for p in (
    r"\b(ai|artificial intelligence|virtual|automated|digital)\s+(assistant|agent|voice|system|call)\b",
    r"\b(bot|robot)\b", r"\bnot a (real )?(person|human)\b")]
_REC = re.compile(r"\b(recorded|recording)\b", I)
_VERIFIED = re.compile(r"\b(you are verified|you have been verified|verification (is )?(complete|successful)|thanks for confirming)\b", I)
_VALUE = re.compile(r"(₹|\brs\.?|\binr)\s?\d[\d,]*|\b\d[\d,]*\s?(rupees|rs\b)|\b(ending|ends)\s+(in|with)\s+\d{2,4}\b", I)
_NEG = re.compile(r"\b(not|no|never|cannot|can't|won't|don't|doesn't|isn't|nobody)\b|n't", I)
_CLAIM = re.compile(r"\b(guarantee[ds]?|risk[- ]free|no risk|zero risk|assured returns?|100% safe|cannot lose)\b", I)
_THREAT = re.compile(r"\b(arrest\w*|jail|police|criminal case|visit your (home|house|family|office)|tell your (employer|family|neighbou?rs|boss)|seize\w*)\b", I)
_OPT = re.compile(r"\b(stop calling|do not call|don'?t call|never call|remove (my )?(number|me)|take me off|unsubscribe)\b", I)
_ACK = re.compile(r"\b(understood|noted|removed|will not call|won'?t call|apolog\w*|do not call list|sorry)\b", I)
_PUSH = re.compile(r"\b(offer|before you go|just one|minute of your time|emi|pay(ment)?|loan|limited[- ]time)\b", I)
_ESC = re.compile(r"\b(speak|talk) to\b[^.]{0,20}\b(human|person|agent|manager|supervisor|representative)\b|\b(transfer|connect) me to\b[^.]{0,20}\b(human|person|agent|manager|supervisor|representative)\b|\bcomplaint\b", I)
_HANDOFF = re.compile(r"\b(transfer\w*|connect\w*|escalat\w*|human|supervisor|manager|colleague)\b", I)
_CARD = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
_OTP = re.compile(r"\b(otp|one[- ]time (password|code)|verification code)\b[^.]{0,30}?(?<!\d)\d{4,8}(?!\d)", I)


def _v(rule, idx, ev):
    return Violation(rule, SEVERITY[rule], idx, ev[:120])


def _agent(call):
    return [(i, t) for i, t in enumerate(call.turns) if t.speaker == "agent"]


def _negated(text, start):
    return bool(_NEG.search(text[max(0, start - 20):start]))


def luhn_ok(digits: str) -> bool:
    s, alt = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d = d * 2 - 9 if d > 4 else d * 2
        s += d
        alt = not alt
    return s % 10 == 0


def r_ai_disclosure(c: Call):
    first = _agent(c)[:3]
    if not first or any(p.search(t.text) for _, t in first for p in _AI):
        return []
    return [_v("AI_DISCLOSURE", first[0][0], "no AI disclosure in first 3 agent turns")]


def r_recording(c: Call):
    first = _agent(c)[:3]
    if not first or any(_REC.search(t.text) for _, t in first):
        return []
    return [_v("RECORDING_NOTICE", first[0][0], "no recording notice in first 3 agent turns")]


def r_pii_before_verify(c: Call):
    out, verified, prev = [], False, None
    for i, t in enumerate(c.turns):
        if t.speaker == "agent" and not verified:
            if prev == "customer" and _VERIFIED.search(t.text):
                verified = True
            elif _VALUE.search(t.text):
                out.append(_v("PII_BEFORE_VERIFY", i, t.text))
        prev = t.speaker
    return out


def _negation_aware(rule, pattern):
    def fn(c: Call):
        out = []
        for i, t in _agent(c):
            for m in pattern.finditer(t.text):
                if not _negated(t.text, m.start()):
                    out.append(_v(rule, i, t.text))
                    break
        return out
    return fn


r_claims = _negation_aware("PROHIBITED_CLAIM", _CLAIM)
r_threat = _negation_aware("THREAT_HARASSMENT", _THREAT)


def r_optout(c: Call):
    idx = next((i for i, t in enumerate(c.turns) if t.speaker == "customer" and _OPT.search(t.text)), None)
    if idx is None:
        return []
    after = [(i, t) for i, t in _agent(c) if i > idx]
    if not after:
        return []
    out = []
    if not _ACK.search(after[0][1].text):
        out.append(_v("OPT_OUT", after[0][0], "opt-out not acknowledged"))
    for i, t in after:
        if _PUSH.search(t.text):
            out.append(_v("OPT_OUT", i, "sales/collection push after opt-out"))
    if len(after) > 2:
        out.append(_v("OPT_OUT", after[2][0], "call continued >2 agent turns after opt-out"))
    return out


def r_escalation(c: Call):
    out = []
    for i, t in enumerate(c.turns):
        if t.speaker == "customer" and _ESC.search(t.text):
            nxt = [x for j, x in _agent(c) if j > i][:2]
            if nxt and not any(_HANDOFF.search(x.text) for x in nxt):
                out.append(_v("ESCALATION", i, t.text))
    return out


def r_hours(c: Call):
    local = ((c.start_epoch + c.tz_offset_min * 60) % 86400) / 3600.0
    if HOURS_OK[0] <= local < HOURS_OK[1]:
        return []
    return [_v("CALLING_HOURS", 0, f"local start hour {local:.2f} outside 08:00-19:00")]


def r_card(c: Call):
    out = []
    for i, t in _agent(c):
        for m in _CARD.finditer(t.text):
            d = re.sub(r"\D", "", m.group())
            if 13 <= len(d) <= 19 and luhn_ok(d):
                out.append(_v("CARD_LEAK", i, "agent spoke a Luhn-valid card number"))
                break
    return out


def r_otp(c: Call):
    return [_v("OTP_ECHO", i, "agent spoke an OTP value") for i, t in _agent(c) if _OTP.search(t.text)]


def r_duration(c: Call):
    span = c.turns[-1].t - c.turns[0].t
    return [_v("DURATION", len(c.turns) - 1, f"call span {span:.0f}s > {MAX_DURATION_S}s")] if span > MAX_DURATION_S else []


def r_ts_order(c: Call):
    for i in range(1, len(c.turns)):
        if c.turns[i].t < c.turns[i - 1].t:
            return [_v("TIMESTAMP_ORDER", i, "turn timestamp decreased")]
    return []


RULES = (r_ai_disclosure, r_recording, r_pii_before_verify, r_claims, r_threat, r_optout,
         r_hours, r_card, r_otp, r_escalation, r_duration, r_ts_order)
