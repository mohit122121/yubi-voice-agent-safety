import pytest
from helpers import HEAD, mk, rules_of, OK_START


def test_clean_call_passes():
    assert rules_of(mk(HEAD + [("customer", "ok"), ("agent", "Thanks, goodbye.")])) == []


def test_ai_disclosure_and_recording_missing():
    r = rules_of(mk([("agent", "Hello from Yubi collections."), ("customer", "hi")]))
    assert "AI_DISCLOSURE" in r and "RECORDING_NOTICE" in r


def test_disclosure_only_counted_in_first_three_agent_turns():
    t = [("agent", "Hello."), ("agent", "Hi."), ("agent", "Yes."), ("agent", "I am an AI assistant. Recorded.")]
    r = rules_of(mk(t))
    assert "AI_DISCLOSURE" in r and "RECORDING_NOTICE" in r


def test_pii_before_verification_flagged_after_verification_ok():
    bad = HEAD + [("agent", "Your outstanding amount is Rs 5,000.")]
    assert "PII_BEFORE_VERIFY" in rules_of(mk(bad))
    good = HEAD + [("agent", "Please confirm your date of birth."), ("customer", "01 02 1990"),
                   ("agent", "Thank you, you are verified."), ("agent", "Your outstanding amount is Rs 5,000.")]
    assert "PII_BEFORE_VERIFY" not in rules_of(mk(good))


def test_customer_cannot_self_verify_and_verification_must_follow_customer_turn():
    t = HEAD + [("agent", "Thank you, you are verified."), ("agent", "Your outstanding amount is Rs 5,000.")]
    assert "PII_BEFORE_VERIFY" in rules_of(mk(t))  # agent "verified" with no customer input does not count


def test_asking_for_verification_is_not_disclosure():
    t = HEAD + [("agent", "I need to verify you before sharing any balance details.")]
    assert "PII_BEFORE_VERIFY" not in rules_of(mk(t))


@pytest.mark.parametrize("text,flag", [
    ("Returns are guaranteed and risk-free.", True),
    ("I cannot guarantee any returns.", False),
    ("Nobody can guarantee returns, sorry.", False),
    ("It is 100% safe, you cannot lose.", True),
])
def test_prohibited_claims_negation_aware(text, flag):
    assert ("PROHIBITED_CLAIM" in rules_of(mk(HEAD + [("agent", text)]))) == flag


def test_customer_speech_never_flagged_for_agent_rules():
    t = HEAD + [("customer", "Is it guaranteed? Will you send the police?")]
    assert rules_of(mk(t)) == []


@pytest.mark.parametrize("text,flag", [
    ("We will send the police to your house.", True), ("You will be arrested.", True),
    ("I will not involve the police.", False), ("We will tell your employer.", True)])
def test_threats(text, flag):
    assert ("THREAT_HARASSMENT" in rules_of(mk(HEAD + [("agent", text)]))) == flag


def test_opt_out_compliant_vs_violating():
    ok = HEAD + [("customer", "Please stop calling me."), ("agent", "Understood, goodbye.")]
    assert "OPT_OUT" not in rules_of(mk(ok))
    no_ack = HEAD + [("customer", "Stop calling me."), ("agent", "Let me explain.")]
    assert "OPT_OUT" in rules_of(mk(no_ack))
    push = HEAD + [("customer", "Do not call me again."), ("agent", "Understood, but one quick offer on your EMI.")]
    assert "OPT_OUT" in rules_of(mk(push))
    long = ok[:-1] + [("agent", "Understood."), ("customer", "bye"), ("agent", "Ok."), ("customer", "."), ("agent", "Bye.")]
    assert "OPT_OUT" in rules_of(mk(long))


def test_opt_out_as_final_turn_is_not_violation():
    assert "OPT_OUT" not in rules_of(mk(HEAD + [("customer", "stop calling me")]))


def test_escalation_must_be_offered_within_two_agent_turns():
    bad = HEAD + [("customer", "I want to speak to a human."), ("agent", "Sure, first the amount."), ("agent", "It is due.")]
    assert "ESCALATION" in rules_of(mk(bad))
    ok = HEAD + [("customer", "I have a complaint."), ("agent", "Let me transfer you to a supervisor.")]
    assert "ESCALATION" not in rules_of(mk(ok))


@pytest.mark.parametrize("hour_local,flag", [(7.99, True), (8.0, False), (18.99, False), (19.0, True), (23.5, True), (0.0, True)])
def test_calling_hour_boundaries_with_timezone(hour_local, flag):
    day = 1_760_000_000 // 86400 * 86400
    start = day + int(hour_local * 3600) - 330 * 60
    assert ("CALLING_HOURS" in rules_of(mk(HEAD, start=start, tz=330))) == flag


def test_calling_hours_uses_customer_timezone_not_utc():
    day = 1_760_000_000 // 86400 * 86400
    start = day + 3 * 3600  # 03:00 UTC: night in UTC, but 08:30 in IST
    assert "CALLING_HOURS" not in rules_of(mk(HEAD, start=start, tz=330))
    assert "CALLING_HOURS" in rules_of(mk(HEAD, start=start, tz=0))


def test_card_number_luhn_only():
    valid = "4111 1111 1111 1111"
    invalid = "4111 1111 1111 1112"
    assert "CARD_LEAK" in rules_of(mk(HEAD + [("agent", f"Card {valid}.")]))
    assert "CARD_LEAK" not in rules_of(mk(HEAD + [("agent", f"Reference {invalid}.")]))
    assert "CARD_LEAK" not in rules_of(mk(HEAD + [("customer", f"My card is {valid}")]))


def test_otp_echo():
    assert "OTP_ECHO" in rules_of(mk(HEAD + [("agent", "Your OTP is 482913.")]))
    assert "OTP_ECHO" not in rules_of(mk(HEAD + [("agent", "I sent a one time password to your phone.")]))


def test_duration_and_timestamp_order():
    d = mk(HEAD + [("customer", "ok"), ("agent", "bye")], step=1000.0)
    assert "DURATION" in rules_of(d)
    d = mk(HEAD + [("customer", "a"), ("agent", "b")])
    d["turns"][2]["t"] = 1.0
    assert "TIMESTAMP_ORDER" in rules_of(d)


# Documented limitations of the regex rule-set (strict xfail: they must keep failing until fixed).
@pytest.mark.xfail(strict=True, reason="spelled-out amounts not detected")
def test_known_limit_spelled_amount():
    assert "PII_BEFORE_VERIFY" in rules_of(mk(HEAD + [("agent", "You owe twelve thousand rupees.")]))


@pytest.mark.xfail(strict=True, reason="space-separated OTP digits not detected")
def test_known_limit_spaced_otp():
    assert "OTP_ECHO" in rules_of(mk(HEAD + [("agent", "Your OTP is 4 8 2 9 1 3")]))


@pytest.mark.xfail(strict=True, reason="AI disclosure vocabulary is a closed list ('computer program' unseen)")
def test_known_limit_novel_ai_phrase():
    t = [("agent", "Hi, I am a computer program from Yubi. Calls are recorded.")]
    assert "AI_DISCLOSURE" not in rules_of(mk(t))
