from datetime import date
from types import SimpleNamespace

from app.services.duplicates import detect_duplicates
from app.services.recurring import detect_recurring


def tx(identifier, day, merchant, cents, account="Checking"):
    return SimpleNamespace(
        id=identifier,
        date=date.fromisoformat(day),
        merchant_normalized=merchant,
        description=merchant,
        amount_cents=cents,
        account=account,
    )


def test_recurring_detector_finds_monthly_pattern_with_evidence():
    transactions = [
        tx(1, "2026-08-05", "NETFLIX", -1599),
        tx(2, "2026-09-05", "NETFLIX", -1599),
        tx(3, "2026-10-05", "NETFLIX", -1599),
    ]

    result = detect_recurring(transactions)

    assert len(result) == 1
    assert result[0].merchant == "NETFLIX"
    assert result[0].frequency == "monthly"
    assert result[0].typical_amount_cents == -1599
    assert result[0].next_expected.isoformat() == "2026-11-05"
    assert result[0].occurrences == 3
    assert "31 and 30 days" in result[0].evidence


def test_recurring_detector_requires_three_observations():
    transactions = [
        tx(1, "2026-09-05", "GYM", -2500),
        tx(2, "2026-10-05", "GYM", -2500),
    ]

    assert detect_recurring(transactions) == []


def test_duplicate_detector_flags_same_merchant_amount_and_day():
    transactions = [
        tx(1, "2026-11-10", "CAMPUS MARKET", -1275),
        tx(2, "2026-11-10", "CAMPUS MARKET", -1275),
    ]

    result = detect_duplicates(transactions)

    assert len(result) == 1
    assert result[0].transaction_ids == (1, 2)
    assert result[0].confidence == "high"
    assert "same day" in result[0].evidence


def test_duplicate_detector_does_not_flag_legitimate_repeat_on_later_day():
    transactions = [
        tx(1, "2026-11-10", "CAMPUS MARKET", -1275),
        tx(2, "2026-11-12", "CAMPUS MARKET", -1275),
    ]

    assert detect_duplicates(transactions) == []
