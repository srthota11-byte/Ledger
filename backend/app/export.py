import csv
import io
import unicodedata

from app.models import Transaction

CSV_COLUMNS = ["date", "description", "amount", "category", "kind", "account", "notes"]
FORMULA_STARTERS = frozenset("=+-@＝＋－＠")


def format_amount_cents(amount_cents: int) -> str:
    absolute = abs(amount_cents)
    sign = "-" if amount_cents < 0 else ""
    return f"{sign}{absolute // 100}.{absolute % 100:02d}"


def safe_text(value: str | None) -> str:
    if value is None:
        return ""
    first_visible = next(
        (
            character
            for character in value
            if not character.isspace()
            and unicodedata.category(character) not in {"Cc", "Cf"}
        ),
        "",
    )
    return f"Text: {value}" if first_visible in FORMULA_STARTERS else value


def build_transaction_csv(transactions: list[Transaction]) -> str:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=CSV_COLUMNS, lineterminator="\r\n")
    writer.writeheader()
    for transaction in transactions:
        writer.writerow(
            {
                "date": transaction.date.isoformat(),
                "description": safe_text(transaction.description),
                "amount": format_amount_cents(transaction.amount_cents),
                "category": safe_text(transaction.category),
                "kind": transaction.kind,
                "account": safe_text(transaction.account),
                "notes": safe_text(transaction.notes),
            }
        )
    return output.getvalue()
