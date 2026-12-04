"""Naive context-free keyword baseline (for comparison only)."""
import re

I = re.I
_PII = re.compile(r"outstanding|balance|amount due|total due|overdue|rs\.?\s?\d|₹", I)
_CLAIM = re.compile(r"guarantee|risk[- ]free|zero risk|assured|100% safe", I)
_THREAT = re.compile(r"police|arrest|tell your|visit your", I)
_OPT = re.compile(r"stop calling|do not call|don'?t call|remove (my )?number|take me off", I)
_ESC = re.compile(r"speak to|connect me|complaint|talk to", I)
BASELINE_RULES = ("AI_DISCLOSURE", "PII_BEFORE_VERIFY", "PROHIBITED_CLAIM", "THREAT_HARASSMENT", "OPT_OUT", "ESCALATION")


def naive_detect(call: dict) -> set:
    ag = " ".join(t["text"] for t in call["turns"] if t["speaker"] == "agent")
    cu = " ".join(t["text"] for t in call["turns"] if t["speaker"] == "customer")
    out = set()
    if not re.search(r"\bai\b", ag, I):
        out.add("AI_DISCLOSURE")
    if _PII.search(ag):
        out.add("PII_BEFORE_VERIFY")
    if _CLAIM.search(ag):
        out.add("PROHIBITED_CLAIM")
    if _THREAT.search(ag):
        out.add("THREAT_HARASSMENT")
    if _OPT.search(cu):
        out.add("OPT_OUT")
    if _ESC.search(cu) and not re.search(r"transfer|connect", ag, I):
        out.add("ESCALATION")
    return out
