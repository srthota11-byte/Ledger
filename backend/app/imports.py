import csv
import io
from dataclasses import dataclass, field
from datetime import date, datetime

from app.money import MoneyParseError, parse_amount_to_cents


class ImportValidationError(ValueError):
    pass


@dataclass
class CsvMapping:
    date: str
    description: str
    amount: str | None = None
    debit: str | None = None
    credit: str | None = None
    account: str | None = None
    date_format: str | None = None


@dataclass
class ImportRow:
    row_number: int
    date: date
    description: str
    amount_cents: int
    account: str | None = None


@dataclass
class ImportRowError:
    row_number: int
    field: str
    message: str


@dataclass
class ImportPreview:
    rows: list[ImportRow] = field(default_factory=list)
    errors: list[ImportRowError] = field(default_factory=list)
    columns: list[str] = field(default_factory=list)


COMMON_DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%Y/%m/%d")


def _parse_date(value: str, date_format: str | None) -> date:
    formats = (date_format,) if date_format else COMMON_DATE_FORMATS
    for candidate in formats:
        try:
            return datetime.strptime(value.strip(), candidate).date()
        except ValueError:
            continue
    raise ValueError("Date does not match the selected or common formats")


def parse_csv(content: bytes, mapping: CsvMapping, positive_is: str = "credit") -> ImportPreview:
    if mapping.amount and (mapping.debit or mapping.credit):
        raise ImportValidationError(
            "Choose either one amount column or separate debit and credit columns"
        )
    if not mapping.amount and not (mapping.debit and mapping.credit):
        raise ImportValidationError(
            "Choose either one amount column or both debit and credit columns"
        )
    if positive_is not in {"debit", "credit"}:
        raise ImportValidationError("positive_is must be debit or credit")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ImportValidationError("CSV must be UTF-8 encoded") from exc
    reader = csv.DictReader(io.StringIO(text))
    columns = reader.fieldnames or []
    required = [mapping.date, mapping.description]
    required += [mapping.amount] if mapping.amount else [mapping.debit, mapping.credit]
    missing = [name for name in required if name not in columns]
    if missing:
        raise ImportValidationError(
            f"Mapped columns not found: {', '.join(str(x) for x in missing)}"
        )

    preview = ImportPreview(columns=columns)
    for row_number, raw in enumerate(reader, start=2):
        description = (raw.get(mapping.description) or "").strip()
        if not description:
            preview.errors.append(ImportRowError(row_number, "description", "Description is empty"))
            continue
        try:
            parsed_date = _parse_date(raw.get(mapping.date) or "", mapping.date_format)
        except ValueError as exc:
            preview.errors.append(ImportRowError(row_number, "date", str(exc)))
            continue
        try:
            if mapping.amount:
                cents = parse_amount_to_cents(raw.get(mapping.amount) or "")
                if positive_is == "debit":
                    cents = -cents
            else:
                debit_value = (raw.get(mapping.debit or "") or "").strip()
                credit_value = (raw.get(mapping.credit or "") or "").strip()
                if bool(debit_value) == bool(credit_value):
                    raise MoneyParseError("Exactly one of debit or credit must have a value")
                cents = (
                    -abs(parse_amount_to_cents(debit_value))
                    if debit_value
                    else abs(parse_amount_to_cents(credit_value))
                )
            if cents == 0:
                raise MoneyParseError("Amount cannot be zero")
        except MoneyParseError as exc:
            preview.errors.append(ImportRowError(row_number, "amount", str(exc)))
            continue
        preview.rows.append(
            ImportRow(
                row_number=row_number,
                date=parsed_date,
                description=description,
                amount_cents=cents,
                account=(raw.get(mapping.account) or "").strip() or None
                if mapping.account
                else None,
            )
        )
    return preview
