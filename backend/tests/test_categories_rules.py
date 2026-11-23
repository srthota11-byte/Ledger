import io
import sqlite3

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

from app.database import create_database
from app.main import create_app


@pytest.fixture
def database(tmp_path):
    return create_database(f"sqlite:///{tmp_path / 'ledger-rules.db'}")


@pytest.fixture
def client(database):
    with TestClient(create_app(database)) as test_client:
        yield test_client


def create_category(client, name):
    response = client.post("/api/categories", json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()


def create_rule(client, merchant, category):
    response = client.post(
        "/api/merchant-rules", json={"merchant": merchant, "category": category}
    )
    assert response.status_code == 201, response.text
    return response.json()


def create_transaction(client, **overrides):
    payload = {
        "date": "2026-11-23",
        "description": "Fictional merchant",
        "amount_cents": -1000,
        **overrides,
    }
    response = client.post("/api/transactions", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_custom_category_persists_and_categories_include_built_in_custom_and_legacy(tmp_path):
    path = tmp_path / "persistent.db"
    database = create_database(f"sqlite:///{path}")
    with TestClient(create_app(database)) as client:
        create_transaction(client, category="Legacy display")
        assert create_category(client, "Campus Life") == {"name": "Campus Life"}
        create_rule(client, "Campus Cafe", "Campus Life")
    database.engine.dispose()

    reopened = create_database(f"sqlite:///{path}")
    with TestClient(create_app(reopened)) as client:
        categories = client.get("/api/categories").json()
        assert "Groceries" in categories
        assert "Campus Life" in categories
        assert "Legacy display" in categories
        assert client.get("/api/merchant-rules").json() == [
            {"id": 1, "merchant": "CAMPUS CAFE", "category": "Campus Life"}
        ]


@pytest.mark.parametrize(
    ("name", "status", "message"),
    [
        ("   ", 422, "blank"),
        ("x" * 81, 422, "80"),
        ("groceries", 409, "already exists"),
    ],
)
def test_category_creation_rejects_blank_long_and_builtin_duplicates(
    client, name, status, message
):
    response = client.post("/api/categories", json={"name": name})

    assert response.status_code == status
    assert message.lower() in response.text.lower()


def test_category_creation_rejects_case_insensitive_custom_and_legacy_duplicates(client):
    create_category(client, "Campus Life")
    create_transaction(client, category="Legacy display")

    custom_duplicate = client.post("/api/categories", json={"name": "campus life"})
    legacy_duplicate = client.post("/api/categories", json={"name": "LEGACY DISPLAY"})

    assert custom_duplicate.status_code == 409
    assert legacy_duplicate.status_code == 409


def test_legacy_database_starts_without_rebuilding_existing_tables(tmp_path):
    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as connection:
        connection.executescript(
            """
            CREATE TABLE import_batches (
                id INTEGER PRIMARY KEY,
                idempotency_key VARCHAR(128) UNIQUE,
                source_hash VARCHAR(64) UNIQUE,
                imported_count INTEGER NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE transactions (
                id INTEGER PRIMARY KEY,
                date DATE NOT NULL,
                description VARCHAR(500) NOT NULL,
                merchant_normalized VARCHAR(250) NOT NULL,
                amount_cents INTEGER NOT NULL,
                category VARCHAR(80) NOT NULL,
                kind VARCHAR(20) NOT NULL,
                account VARCHAR(120),
                notes TEXT,
                import_batch_id INTEGER,
                source_row INTEGER,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE merchant_rules (
                id INTEGER PRIMARY KEY,
                pattern VARCHAR(200) UNIQUE NOT NULL,
                category VARCHAR(80) NOT NULL
            );
            INSERT INTO transactions (
                date, description, merchant_normalized, amount_cents, category, kind
            ) VALUES (
                '2026-11-20', 'Legacy record', 'LEGACY RECORD', -500,
                'Legacy category', 'expense'
            );
            """
        )

    database = create_database(f"sqlite:///{path}")
    with TestClient(create_app(database)) as client:
        assert client.get("/api/transactions").json()["total"] == 1
        assert "Legacy category" in client.get("/api/categories").json()
        assert create_category(client, "New category") == {"name": "New category"}


def test_merchant_rules_reject_empty_duplicate_and_unknown_targets(client):
    create_category(client, "Coffee budget")

    empty = client.post(
        "/api/merchant-rules", json={"merchant": "***", "category": "Coffee budget"}
    )
    unknown = client.post(
        "/api/merchant-rules", json={"merchant": "Cafe", "category": "Missing"}
    )
    first = create_rule(client, "SQ *Blue Bottle #1042 CA", "Coffee budget")
    duplicate = client.post(
        "/api/merchant-rules", json={"merchant": "BLUE BOTTLE", "category": "Coffee budget"}
    )

    assert empty.status_code == 422
    assert "normalized merchant" in empty.text.lower()
    assert unknown.status_code == 422
    assert "unknown category" in unknown.text.lower()
    assert first["merchant"] == "BLUE BOTTLE"
    assert duplicate.status_code == 409
    assert "already exists" in duplicate.text.lower()


def test_category_precedence_and_kind_inference_are_independent(client):
    create_category(client, "Coffee budget")
    create_category(client, "Manual override")
    create_rule(client, "Blue Bottle", "Coffee budget")

    ruled = create_transaction(client, description="SQ *BLUE BOTTLE #1042 CA")
    explicit = create_transaction(
        client,
        description="SQ *BLUE BOTTLE #1042 CA",
        category="Manual override",
    )
    inferred_income = create_transaction(
        client,
        description="ACME PAYROLL",
        amount_cents=100_00,
        category="Manual override",
    )
    explicit_kind = create_transaction(
        client,
        description="ACME PAYROLL",
        amount_cents=100_00,
        category="Manual override",
        kind="transfer",
    )

    assert (ruled["category"], ruled["kind"]) == ("Coffee budget", "expense")
    assert (explicit["category"], explicit["kind"]) == ("Manual override", "expense")
    assert inferred_income["kind"] == "income"
    assert explicit_kind["kind"] == "transfer"


def test_rule_edit_and_delete_are_prospective_and_preserve_dashboard_semantics(client):
    create_category(client, "Career")
    rule = create_rule(client, "ACME PAYROLL", "Career")
    first = create_transaction(client, description="ACME PAYROLL", amount_cents=100_00)

    edited = client.patch(
        f"/api/merchant-rules/{rule['id']}", json={"merchant": "ACME PAYROLL", "category": "Other"}
    )
    second = create_transaction(client, description="ACME PAYROLL", amount_cents=100_00)
    deleted = client.delete(f"/api/merchant-rules/{rule['id']}")
    third = create_transaction(client, description="ACME PAYROLL", amount_cents=100_00)

    assert edited.status_code == 200
    assert deleted.status_code == 204
    assert first["category"] == "Career"
    assert second["category"] == "Other"
    assert third["category"] == "Income"
    assert [first["kind"], second["kind"], third["kind"]] == ["income"] * 3
    dashboard = client.get("/api/dashboard").json()
    assert dashboard["income_cents"] == 300_00
    assert dashboard["expense_cents"] == 0
    assert dashboard["net_cash_flow_cents"] == 300_00


def test_csv_commit_applies_rules_and_loads_them_once(client, database):
    create_category(client, "Coffee budget")
    create_rule(client, "Blue Bottle", "Coffee budget")
    statements = []

    def count_rule_queries(_connection, _cursor, statement, _parameters, _context, _many):
        if "FROM merchant_rules" in statement:
            statements.append(statement)

    event.listen(database.engine, "before_cursor_execute", count_rule_queries)
    csv_bytes = (
        b"Date,Description,Amount\n"
        b"2026-11-20,BLUE BOTTLE,4.00\n"
        b"2026-11-21,SQ *BLUE BOTTLE #1042 CA,5.00\n"
    )
    response = client.post(
        "/api/imports/commit",
        files={"file": ("fictional.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={
            "mapping": '{"date":"Date","description":"Description","amount":"Amount"}',
            "positive_is": "debit",
            "idempotency_key": "rule-import-1",
        },
    )

    assert response.status_code == 201, response.text
    transactions = client.get("/api/transactions").json()["items"]
    assert [item["category"] for item in transactions] == ["Coffee budget"] * 2
    assert [item["kind"] for item in transactions] == ["expense"] * 2
    assert len(statements) == 1


def test_delete_all_removes_custom_categories_rules_and_transactions(client):
    create_category(client, "Coffee budget")
    create_rule(client, "Blue Bottle", "Coffee budget")
    create_transaction(client, description="Blue Bottle")

    assert client.delete("/api/settings/data").status_code == 204

    categories = client.get("/api/categories").json()
    assert "Coffee budget" not in categories
    assert "Groceries" in categories
    assert client.get("/api/merchant-rules").json() == []
    assert client.get("/api/transactions").json()["total"] == 0
