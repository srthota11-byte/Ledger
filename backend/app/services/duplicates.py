from dataclasses import dataclass
from datetime import date


@dataclass
class DuplicateCandidate:
    transaction_ids: tuple[int, int]
    merchant: str
    amount_cents: int
    dates: tuple[date, date]
    confidence: str
    evidence: str


def detect_duplicates(transactions) -> list[DuplicateCandidate]:
    ordered = sorted(transactions, key=lambda item: (item.date, item.id))
    results = []
    for index, left in enumerate(ordered):
        for right in ordered[index + 1 :]:
            days = (right.date - left.date).days
            if days > 1:
                break
            if left.amount_cents >= 0 or right.amount_cents >= 0:
                continue
            same_account = (left.account or "") == (right.account or "")
            if (
                left.merchant_normalized == right.merchant_normalized
                and left.amount_cents == right.amount_cents
                and same_account
                and days == 0
            ):
                results.append(
                    DuplicateCandidate(
                        transaction_ids=(left.id, right.id),
                        merchant=left.merchant_normalized,
                        amount_cents=left.amount_cents,
                        dates=(left.date, right.date),
                        confidence="high",
                        evidence="Same merchant, amount, account, and same day",
                    )
                )
    return results
