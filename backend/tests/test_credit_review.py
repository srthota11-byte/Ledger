import csv
import io
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.database import create_database
from app.main import create_app


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(create_database(f"sqlite:///{tmp_path / 'credits.db'}"))) as client:
        yield client


def create(client, description="Fictional Pay", amount=120000, **fields):
    response = client.post("/api/transactions", json={
        "date": "2026-11-25", "description": description, "amount_cents": amount, **fields,
    })
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.parametrize("separate", [False, True])
def test_credit_import_modes_and_idempotency(client, separate):
    mapping = {"date": "Date", "description": "Description"}
    if separate:
        mapping.update(debit="Debit", credit="Credit")
        content = b"Date,Description,Debit,Credit\n2026-11-25,Fictional Pay,,1200.00\n"
    else:
        mapping["amount"] = "Amount"
        content = b"Date,Description,Amount\n2026-11-25,Fictional Pay,1200.00\n"
    form = {"mapping": json.dumps(mapping), "positive_is": "credit",
            "idempotency_key": "fictional-credit-import"}
    for expected in (201, 200):
        response = client.post("/api/imports/commit", data=form,
                               files={"file": ("fictional.csv", content, "text/csv")})
        assert response.status_code == expected, response.text
    page = client.get("/api/transactions?needs_review=true").json()
    assert page["total"] == 1
    row = page["items"][0]
    assert (row["amount_cents"], row["kind"], row["needs_review"]) == (120000, "needs_review", True)
    assert client.get("/api/dashboard").json()["income_cents"] == 0


@pytest.mark.parametrize("description,expected", [
    ("Fictional Pay", "needs_review"), ("Deposit", "needs_review"),
    ("ACH deposit", "needs_review"), ("Grocery refund", "needs_review"),
    ("Savings transfer", "needs_review"), ("PAYROLL REFUND", "needs_review"),
    ("SALARY TRANSFER", "needs_review"), ("PAYROLL REVERSAL", "needs_review"),
    ("Salary returned", "needs_review"), ("Not salary", "needs_review"),
    ("Payroll adjustment", "needs_review"),
    ("ACME PAYROLL", "income"), ("Salary deposit", "income"),
    ("Payrollish", "needs_review"),
])
def test_automatic_manual_credit_inference(client, description, expected):
    client.post("/api/merchant-rules", json={"merchant": description, "category": "Shopping"})
    row = create(client, description)
    assert row["kind"] == expected
    assert row["category"] == "Shopping"
    assert create(client, description, -500)["kind"] == "expense"


@pytest.mark.parametrize("kind", ["income", "refund", "transfer", "expense"])
def test_explicit_type_and_category_win(client, kind):
    row = create(client, "Deposit refund transfer salary", kind=kind, category="Housing")
    assert row["kind"] == kind
    assert row["needs_review"] is False
    assert row["category"] == "Housing"


def test_unrelated_edit_preserves_review_and_exact_amount(client):
    row = create(client)
    updated = client.patch(f"/api/transactions/{row['id']}", json={
        "notes": "Check source", "category": "Income", "description": "Salary",
    }).json()
    assert updated["kind"] == "needs_review"
    assert updated["needs_review"] is True
    assert updated["amount_cents"] == 120000


def test_review_kind_requires_a_positive_credit(client):
    row = create(client)
    response = client.patch(f"/api/transactions/{row['id']}", json={"amount_cents": -500})
    assert response.status_code == 422
    assert "Choose a type" in response.text
    assert client.patch(f"/api/transactions/{row['id']}", json={
        "amount_cents": -500, "kind": "expense",
    }).status_code == 200
    assert client.post("/api/transactions", json={
        "date": "2026-11-25", "description": "Negative", "amount_cents": -500,
        "kind": "needs_review",
    }).status_code == 422


def test_review_range_and_classification_accounting_and_export(client):
    create(client, "Groceries", -5000, category="Other")
    pay = create(client)
    refund = create(client, "Grocery refund", 1000)
    transfer = create(client, "Savings transfer", 3000)
    client.patch(f"/api/transactions/{transfer['id']}", json={"date": "2026-11-26"})
    params = {"start_date": "2026-11-25", "end_date": "2026-11-25"}
    pending = client.get("/api/dashboard", params=params).json()
    assert tuple(pending[key] for key in (
        "income_cents", "expense_cents", "net_cash_flow_cents"
    )) == (0, 5000, -5000)
    assert (pending["unresolved_credit_count"], pending["unresolved_credit_cents"]) == (2, 121000)
    assert pending["spending_by_category"] == [{"category": "Other", "amount_cents": 5000}]
    review_page = client.get("/api/transactions", params={**params, "needs_review": True}).json()
    assert review_page["total"] == 2
    exported = list(csv.DictReader(io.StringIO(client.get("/api/transactions/export").text)))
    assert len(exported) == 4
    exported_pay = next(row for row in exported if row["description"] == "Fictional Pay")
    assert (exported_pay["amount"], exported_pay["kind"]) == ("1200.00", "needs_review")
    for row, kind in [(pay, "income"), (refund, "refund"), (transfer, "transfer")]:
        response = client.patch(f"/api/transactions/{row['id']}", json={"kind": kind})
        assert response.status_code == 200
    after = client.get("/api/dashboard").json()
    assert tuple(after[key] for key in (
        "income_cents", "expense_cents", "net_cash_flow_cents"
    )) == (120000, 4000, 116000)
    assert after["unresolved_credit_count"] == 0
    assert client.get("/api/transactions?needs_review=true").json()["total"] == 0


def test_prior_database_upgrade_and_reopened_decisions(tmp_path):
    path = tmp_path / "prior.db"
    # Schema from 273bad6: no kind_confirmed column and no destructive migration.
    with sqlite3.connect(path) as connection:
        connection.executescript("""
            CREATE TABLE transactions (
                id INTEGER PRIMARY KEY, date DATE NOT NULL, description VARCHAR(500) NOT NULL,
                merchant_normalized VARCHAR(250) NOT NULL, amount_cents INTEGER NOT NULL,
                category VARCHAR(80) NOT NULL, kind VARCHAR(20) NOT NULL,
                account VARCHAR(120), notes TEXT, import_batch_id INTEGER, source_row INTEGER,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            INSERT INTO transactions (
                date, description, merchant_normalized, amount_cents, category, kind
            )
            VALUES ('2026-11-25', 'Legacy Pay', 'LEGACY PAY', 120000, 'Other', 'expense');
        """)
    database = create_database(f"sqlite:///{path}")
    with TestClient(create_app(database)) as client:
        row = client.get("/api/transactions?needs_review=true").json()["items"][0]
        assert (row["kind"], row["amount_cents"], row["needs_review"]) == ("expense", 120000, True)
        updated = client.patch("/api/transactions/1", json={"notes": "Unrelated"}).json()
        assert (updated["kind"], updated["amount_cents"], updated["needs_review"]) == (
            "expense", 120000, True,
        )
        assert client.get("/api/dashboard").json()["unresolved_credit_cents"] == 120000
        assert client.get("/api/dashboard").json()["monthly_spending"] == []
        client.patch("/api/transactions/1", json={"kind": "income"})
        pending = create(client, "Unknown credit", 1234)
    database.engine.dispose()
    reopened = create_database(f"sqlite:///{path}")
    with TestClient(create_app(reopened)) as client:
        assert client.get("/api/dashboard").json()["income_cents"] == 120000
        rows = client.get("/api/transactions?needs_review=true").json()["items"]
        assert [row["id"] for row in rows] == [pending["id"]]
        assert rows[0]["kind"] == "needs_review"
