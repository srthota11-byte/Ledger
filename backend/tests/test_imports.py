from decimal import Decimal

import pytest

from app.categorization import categorize, normalize_merchant
from app.imports import CsvMapping, ImportValidationError, parse_csv
from app.money import parse_amount_to_cents


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("12.34", 1234),
        ("$1,234.56", 123456),
        ("(42.10)", -4210),
        ("-0.01", -1),
        (Decimal("0.10"), 10),
    ],
)
def test_amount_parser_preserves_exact_cents(raw, expected):
    assert parse_amount_to_cents(raw) == expected


def test_csv_parser_supports_separate_debit_and_credit_columns():
    content = (
        b"Posted,Details,Debit,Credit,Account\n"
        b"11/01/2026,CAMPUS MARKET,12.34,,Checking\n"
        b"11/02/2026,PAYROLL,,500.00,Checking\n"
    )
    mapping = CsvMapping(
        date="Posted",
        description="Details",
        debit="Debit",
        credit="Credit",
        account="Account",
        date_format="%m/%d/%Y",
    )

    result = parse_csv(content, mapping)

    assert [row.amount_cents for row in result.rows] == [-1234, 50000]
    assert result.rows[0].date.isoformat() == "2026-11-01"
    assert result.rows[0].account == "Checking"
    assert result.errors == []


def test_csv_parser_applies_explicit_positive_is_debit_convention():
    content = b"Date,Description,Amount\n2026-11-03,Coffee,4.25\n"
    mapping = CsvMapping(date="Date", description="Description", amount="Amount")

    result = parse_csv(content, mapping, positive_is="debit")

    assert result.rows[0].amount_cents == -425


def test_csv_parser_accepts_bom_and_quoted_header_containing_comma():
    content = (
        b'\xef\xbb\xbf"Posted, date",Description,Amount\n'
        b'2026-11-03,Coffee,4.25\n'
    )
    mapping = CsvMapping(date="Posted, date", description="Description", amount="Amount")

    result = parse_csv(content, mapping, positive_is="debit")

    assert result.columns == ["Posted, date", "Description", "Amount"]
    assert result.rows[0].amount_cents == -425


def test_csv_parser_reports_invalid_rows_without_hiding_them():
    content = (
        b"Date,Description,Amount\n"
        b"2026-11-03,Coffee,4.25\n"
        b"not-a-date,Book,18.00\n"
        b"2026-11-05,Transit,not-money\n"
    )
    mapping = CsvMapping(date="Date", description="Description", amount="Amount")

    result = parse_csv(content, mapping, positive_is="debit")

    assert len(result.rows) == 1
    assert [(error.row_number, error.field) for error in result.errors] == [
        (3, "date"),
        (4, "amount"),
    ]


def test_csv_parser_rejects_ambiguous_amount_mapping():
    mapping = CsvMapping(
        date="Date",
        description="Description",
        amount="Amount",
        debit="Debit",
        credit="Credit",
    )

    with pytest.raises(ImportValidationError, match="either one amount column"):
        parse_csv(b"Date,Description,Amount,Debit,Credit\n", mapping)


@pytest.mark.parametrize(
    ("description", "amount", "expected"),
    [
        ("TRADER JOE'S #123", -2450, "Groceries"),
        ("UCSD PAYROLL", 120000, "Income"),
        ("NETFLIX.COM", -1599, "Subscriptions"),
        ("Unknown merchant", -1000, "Other"),
    ],
)
def test_categorization_rules_are_transparent(description, amount, expected):
    assert categorize(description, amount) == expected


def test_merchant_normalization_removes_payment_noise():
    assert normalize_merchant("SQ *BLUE BOTTLE #1042 CA") == "BLUE BOTTLE"
