import csv
import io
import re

import pytest
from fastapi.testclient import TestClient

from app.database import create_database
from app.main import create_app


@pytest.fixture
def client(tmp_path):
    database = create_database(f"sqlite:///{tmp_path / 'export.db'}")
    with TestClient(create_app(database)) as test_client:
        yield test_client


def create_transaction(
    client,
    *,
    day="2026-11-23",
    description="Fictional purchase",
    amount_cents=-1234,
    category="Other",
    kind="expense",
    account=None,
    notes=None,
):
    response = client.post(
        "/api/transactions",
        json={
            "date": day,
            "description": description,
            "amount_cents": amount_cents,
            "category": category,
            "kind": kind,
            "account": account,
            "notes": notes,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def export_rows(client):
    response = client.get("/api/transactions/export")
    return response, list(csv.DictReader(io.StringIO(response.text)))


def test_empty_export_is_utf8_header_only_attachment(client):
    response, rows = export_rows(client)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv; charset=utf-8")
    assert re.fullmatch(
        r'attachment; filename="ledger-transactions-\d{4}-\d{2}-\d{2}\.csv"',
        response.headers["content-disposition"],
    )
    assert response.headers["cache-control"] == "no-store"
    assert response.text == "date,description,amount,category,kind,account,notes\r\n"
    assert rows == []


def test_export_exposes_generated_filename_to_local_frontend(client):
    response = client.get(
        "/api/transactions/export",
        headers={"Origin": "http://127.0.0.1:5173"},
    )

    assert response.status_code == 200
    assert response.headers["access-control-expose-headers"] == "Content-Disposition"


def test_export_includes_every_row_beyond_listing_page_in_stable_order(client):
    for index in range(27):
        create_transaction(
            client,
            day="2026-11-22" if index in {0, 26} else "2026-11-23",
            description=f"Fictional row {index:02d}",
            amount_cents=-(index + 1),
        )

    page = client.get("/api/transactions", params={"page_size": 25}).json()
    response, rows = export_rows(client)

    assert page["total"] == 27
    assert len(page["items"]) == 25
    assert response.status_code == 200
    assert len(rows) == 27
    assert [row["description"] for row in rows] == [
        "Fictional row 00",
        "Fictional row 26",
        *[f"Fictional row {index:02d}" for index in range(1, 26)],
    ]


def test_export_formats_exact_signed_amounts_for_every_transaction_kind(client):
    cases = [
        ("Expense", -123, "expense", "-1.23"),
        ("Income", 456789, "income", "4567.89"),
        ("Refund", 1, "refund", "0.01"),
        ("Transfer", -50, "transfer", "-0.50"),
    ]
    for description, cents, kind, _expected in cases:
        create_transaction(
            client,
            description=description,
            amount_cents=cents,
            category="Other",
            kind=kind,
        )

    _response, rows = export_rows(client)

    assert [(row["kind"], row["amount"]) for row in rows] == [
        (kind, expected) for _description, _cents, kind, expected in cases
    ]
    assert all(not row["amount"].startswith("Text: ") for row in rows)
    assert all(row["account"] == "" and row["notes"] == "" for row in rows)


def test_unicode_quotes_commas_and_multiline_text_round_trip(client):
    create_transaction(
        client,
        description='Café, "West"\nSecond line ☕',
        account="Fictional checking, shared",
        notes='Line one\nLine "two", with emoji 🌿',
    )

    _response, rows = export_rows(client)

    assert rows == [
        {
            "date": "2026-11-23",
            "description": 'Café, "West"\nSecond line ☕',
            "amount": "-12.34",
            "category": "Other",
            "kind": "expense",
            "account": "Fictional checking, shared",
            "notes": 'Line one\nLine "two", with emoji 🌿',
        }
    ]


def test_export_neutralizes_risky_text_after_whitespace_and_controls_without_mutation(client):
    stored = create_transaction(
        client,
        description="  =SUM(A1:A2)",
        amount_cents=-1234,
        category="\t＋1",
        account="\u200b-10",
        notes="\n＠cmd",
    )

    _response, rows = export_rows(client)
    persisted = client.get("/api/transactions").json()["items"][0]

    assert rows[0] == {
        "date": "2026-11-23",
        "description": "Text:   =SUM(A1:A2)",
        "amount": "-12.34",
        "category": "Text: \t＋1",
        "kind": "expense",
        "account": "Text: \u200b-10",
        "notes": "Text: \n＠cmd",
    }
    assert persisted["description"] == stored["description"] == "  =SUM(A1:A2)"
    assert persisted["category"] == stored["category"] == "\t＋1"
    assert persisted["account"] == stored["account"] == "\u200b-10"
    assert persisted["notes"] == stored["notes"] == "\n＠cmd"
