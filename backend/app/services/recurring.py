from calendar import monthrange
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from statistics import median


@dataclass
class RecurringCandidate:
    merchant: str
    typical_amount_cents: int
    frequency: str
    last_observed: date
    next_expected: date
    confidence: str
    occurrences: int
    evidence: str


FREQUENCIES = (
    ("weekly", 7, 2),
    ("monthly", 30, 4),
    ("quarterly", 91, 8),
    ("annual", 365, 20),
)
FREQUENCY_DAYS = {name: days for name, days, _tolerance in FREQUENCIES}


def project_next_date(last_observed: date, frequency: str) -> date:
    if frequency == "monthly":
        year = last_observed.year + (1 if last_observed.month == 12 else 0)
        month = 1 if last_observed.month == 12 else last_observed.month + 1
        return date(year, month, min(last_observed.day, monthrange(year, month)[1]))
    if frequency == "quarterly":
        total_months = last_observed.year * 12 + last_observed.month - 1 + 3
        year, zero_based_month = divmod(total_months, 12)
        month = zero_based_month + 1
        return date(year, month, min(last_observed.day, monthrange(year, month)[1]))
    if frequency == "annual":
        year = last_observed.year + 1
        return date(
            year,
            last_observed.month,
            min(last_observed.day, monthrange(year, last_observed.month)[1]),
        )
    return last_observed + timedelta(days=FREQUENCY_DAYS[frequency])


def detect_recurring(transactions) -> list[RecurringCandidate]:
    groups = defaultdict(list)
    for transaction in transactions:
        if transaction.amount_cents < 0:
            groups[transaction.merchant_normalized].append(transaction)

    candidates = []
    for merchant, items in groups.items():
        if len(items) < 3:
            continue
        items.sort(key=lambda item: item.date)
        amounts = [abs(item.amount_cents) for item in items]
        typical = int(median(amounts))
        if any(abs(amount - typical) > max(100, typical * 0.1) for amount in amounts):
            continue
        intervals = [
            (right.date - left.date).days
            for left, right in zip(items, items[1:], strict=False)
        ]
        best = min(FREQUENCIES, key=lambda option: abs(median(intervals) - option[1]))
        frequency, expected_days, tolerance = best
        if any(abs(interval - expected_days) > tolerance for interval in intervals):
            continue
        candidates.append(
            RecurringCandidate(
                merchant=merchant,
                typical_amount_cents=-typical,
                frequency=frequency,
                last_observed=items[-1].date,
                next_expected=project_next_date(items[-1].date, frequency),
                confidence="high" if len(items) >= 4 else "medium",
                occurrences=len(items),
                evidence=(
                    f"{len(items)} similar charges spaced "
                    f"{(' and '.join(map(str, intervals)))} days apart"
                ),
            )
        )
    return sorted(candidates, key=lambda item: item.next_expected)
