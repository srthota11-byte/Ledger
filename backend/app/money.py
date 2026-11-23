from decimal import ROUND_HALF_UP, Decimal, InvalidOperation


class MoneyParseError(ValueError):
    """Raised when a bank amount cannot be represented as cents."""


def parse_amount_to_cents(value: str | Decimal) -> int:
    """Parse a currency value without ever converting through binary float."""
    if isinstance(value, Decimal):
        amount = value
    else:
        text = str(value).strip()
        if not text:
            raise MoneyParseError("Amount is empty")
        negative_parentheses = text.startswith("(") and text.endswith(")")
        if negative_parentheses:
            text = text[1:-1]
        text = text.replace("$", "").replace(",", "").strip()
        try:
            amount = Decimal(text)
        except InvalidOperation as exc:
            raise MoneyParseError(f"Invalid amount: {value}") from exc
        if negative_parentheses:
            amount = -amount

    quantized = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if quantized != amount:
        raise MoneyParseError("Amount has more than two decimal places")
    return int(quantized * 100)
