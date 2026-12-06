"""Seeded fictional statements. Labels are generator intent, not real-world truth."""

import csv
import hashlib
import io
import random
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class Row:
    date: str
    description: str
    cents: int
    kind: str
    account: str = "Fictional checking"


def generate_rows(size: int, seed: int) -> list[Row]:
    if size < 10 or size % 10:
        raise ValueError("Size must be a positive multiple of ten (at least ten)")
    rng = random.Random(seed)
    rows = []
    for group in range(size // 10):
        day = (date(2026, 1, 1) + timedelta(days=group % 365)).isoformat()
        rows.extend(
            [
                Row(day, "Fictional Salary", 200000, "income"),
                Row(day, "Fictional Cafe refund", 500, "refund"),
                Row(day, "Fictional savings transfer", -25000, "transfer"),
                Row(day, "Fictional Pay", 12000, "needs_review"),
            ]
        )
        for _ in range(4):
            rows.append(
                Row(
                    day,
                    f"Fictional Cafe {rng.randrange(20):02}",
                    -rng.randrange(100, 20001),
                    "expense",
                )
            )
        # Two legitimate identical purchases; preserve both inside a statement.
        purchase = Row(day, "Fictional Cafe repeated", -1750, "expense")
        rows.extend([purchase, purchase])
    return rows


def decimal_amount(cents: int) -> str:
    return f"{'-' if cents < 0 else ''}{abs(cents) // 100}.{abs(cents) % 100:02}"


def csv_bytes(rows: list[Row]) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(["Date", "Description", "Amount", "Account"])
    writer.writerows((r.date, r.description, decimal_amount(r.cents), r.account) for r in rows)
    return stream.getvalue().encode("utf-8")


def expected_totals(rows: list[Row]) -> dict[str, int]:
    income = sum(r.cents for r in rows if r.kind == "income" and r.cents > 0)
    spend = -sum(r.cents for r in rows if r.kind == "expense" and r.cents < 0)
    refunds = sum(r.cents for r in rows if r.kind == "refund" and r.cents > 0)
    expense = max(0, spend - refunds)
    unresolved = [r for r in rows if r.kind == "needs_review"]
    return {
        "income_cents": income,
        "expense_cents": expense,
        "net_cash_flow_cents": income - expense,
        "unresolved_credit_count": len(unresolved),
        "unresolved_credit_cents": sum(r.cents for r in unresolved),
    }


def manifest(rows: list[Row]) -> dict:
    content = csv_bytes(rows)
    return {
        "rows": len(rows),
        "bytes": len(content),
        "sha256": hashlib.sha256(content).hexdigest(),
        "intended_mix": dict(Counter(r.kind for r in rows)),
        "identical_row_excess": len(rows) - len(set(rows)),
        "deliberate_identical_purchase_pairs": len(rows) // 10,
        "expected_classified_totals": expected_totals(rows),
    }
