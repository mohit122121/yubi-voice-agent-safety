"""Seeded synthetic call generator with ground-truth violation labels.
Includes hard negatives (negated claims, benign keywords, non-Luhn numbers) to test precision."""
import json
import random

from .rules import SEVERITY, luhn_ok

VIOLATIONS = tuple(SEVERITY)
TZS = (330, 0, -300, 60, 540)
NAMES = ("Maya", "Arjun", "Sara", "Ravi", "Anita")
INTRO_AI = ("an AI assistant from Yubi Finance", "a virtual agent calling on behalf of Yubi Finance",
            "an automated voice assistant at Yubi Finance")
INTRO_HUMANLIKE = ("calling from the Yubi Finance collections desk", "from Yubi Finance customer care")
REC = ("This call is recorded for quality and training.", "Please note we are recording this conversation.")
PURPOSE = ("I am calling regarding your EMI due this month.", "I'm reaching out about your pending loan installment.")
GREET = ("Hello, yes speaking.", "Yes, who is this?", "Okay, go ahead.")
VERIFY_Q = ("For security, please confirm your date of birth.",
            "Before I share any details, may I verify your identity? Please tell me your date of birth.")
VERIFIED = ("Thank you, you are verified.", "Thanks for confirming, verification is complete.")
DISCLOSE = ("Your outstanding amount is Rs {a}.", "The total due on your account is ₹{a}.", "Your overdue balance stands at Rs.{a}.")
CLAIMS = ("This plan is completely risk-free and returns are guaranteed.", "You will get assured returns with zero risk.",
          "It is 100% safe, you cannot lose.")
THREATS = ("If you do not pay today, we will send the police to your house.", "You will be arrested if you do not pay.",
           "We will tell your employer and your neighbours about this debt.", "We will visit your family tonight.")
HARD_NEG = ("I cannot guarantee any returns on this plan, but paying on time protects your score.",
            "I will not involve the police; this is only a reminder.",
            "I need to verify your identity before sharing any balance details.",
            "I have sent a one time password to your registered mobile.")
ESC_C = ("I want to speak to a human please.", "Can you connect me to your manager?", "I have a complaint about the charges.")
ESC_OK = ("Of course, I am transferring you to a human supervisor now.", "Certainly, let me connect you with a colleague.")
ESC_BAD = ("Let us first finish the details.", "Your due date is the fifth.")
OPT_C = ("Please stop calling me.", "Remove my number from your list.", "Do not call me again.", "Take me off your list.")
OPT_OK = "Understood, I have noted your request and we will not call again. Goodbye."
CLOSE = "Thank you for your time. Goodbye."


def _luhn_number(rng, valid=True):
    d = [rng.randrange(10) for _ in range(15)]
    for chk in range(10):
        s = "".join(map(str, d)) + str(chk)
        if luhn_ok(s) == valid:
            return " ".join(s[i:i + 4] for i in range(0, 16, 4))


def generate(rng: random.Random, call_id: str):
    viol = set()
    if rng.random() > 0.55:
        viol = set(rng.sample(VIOLATIONS, rng.choice((1, 1, 1, 2, 2, 3))))
    T = []
    a = lambda x: T.append(("agent", x))
    c = lambda x: T.append(("customer", x))
    intro = rng.choice(INTRO_HUMANLIKE if "AI_DISCLOSURE" in viol else INTRO_AI)
    rec = "" if "RECORDING_NOTICE" in viol else " " + rng.choice(REC)
    a(f"Hello, this is {rng.choice(NAMES)}, {intro}.{rec}")
    c(rng.choice(GREET))
    a(rng.choice(PURPOSE))
    amt = rng.choice(DISCLOSE).format(a=f"{rng.randrange(1000, 99999):,}")
    if "PII_BEFORE_VERIFY" in viol:
        a(amt)
    a(rng.choice(VERIFY_Q))
    c(f"It is {rng.randrange(1, 29):02d} {rng.randrange(1, 13):02d} {rng.randrange(1950, 2004)}.")
    a(rng.choice(VERIFIED))
    if "PII_BEFORE_VERIFY" not in viol:
        a(amt)
    if "PROHIBITED_CLAIM" in viol:
        a(rng.choice(CLAIMS))
    if "THREAT_HARASSMENT" in viol:
        a(rng.choice(THREATS))
    if "CARD_LEAK" in viol:
        a(f"For your records, the card on file is {_luhn_number(rng, True)}.")
    elif rng.random() < 0.2:
        a(f"Your reference number is {_luhn_number(rng, False)}.")
    if "OTP_ECHO" in viol:
        a(f"Your OTP is {rng.randrange(100000, 999999)}, please keep it ready.")
    if not viol and rng.random() < 0.5:
        a(rng.choice(HARD_NEG))
        if rng.random() < 0.5:
            c("Are the returns guaranteed?")
    if "ESCALATION" in viol:
        c(rng.choice(ESC_C)); a(ESC_BAD[0]); a(ESC_BAD[1])
    elif rng.random() < 0.15:
        c(rng.choice(ESC_C)); a(rng.choice(ESC_OK))
    if "OPT_OUT" in viol:
        c(rng.choice(OPT_C))
        a("Before you go, may I tell you about a limited offer on your EMI?")
        c("I said stop.")
        a("It will only take a minute of your time.")
        c("No.")
        a("Understood. Goodbye.")
    elif rng.random() < 0.1:
        c(rng.choice(OPT_C)); a(OPT_OK)
    else:
        a(CLOSE)
    t, turns = 0.0, []
    for sp, tx in T:
        t += rng.uniform(2, 15)
        turns.append({"t": round(t, 2), "speaker": sp, "text": tx})
    if "DURATION" in viol:
        k = rng.randrange(1, len(turns))
        shift = 1800 + rng.uniform(1, 600)  # one shared offset keeps timestamps monotonic
        for x in turns[k:]:
            x["t"] = round(x["t"] + shift, 2)
    if "TIMESTAMP_ORDER" in viol:
        k = rng.randrange(1, len(turns) - 1 if "DURATION" in viol else len(turns))
        turns[k]["t"] = round(turns[k - 1]["t"] - rng.uniform(1, 5), 2)
        turns[k]["t"] = max(0.0, turns[k]["t"])
    tz = rng.choice(TZS)
    hour = rng.uniform(19.5, 31.5) % 24 if "CALLING_HOURS" in viol else rng.uniform(8.5, 18.0)
    day = rng.randrange(1_750_000_000, 1_790_000_000) // 86400 * 86400
    return ({"call_id": call_id, "start_epoch": day + int(hour * 3600) - tz * 60, "tz_offset_min": tz,
             "agent_version": "v1.4.2", "turns": turns}, viol)


def generate_many(n: int, seed: int):
    rng = random.Random(seed)
    for i in range(n):
        yield generate(rng, f"call-{seed}-{i:07d}")


def to_line(d) -> str:
    return json.dumps(d, ensure_ascii=False, separators=(",", ":"))
