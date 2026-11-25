import io

import pytest
from fastapi.testclient import TestClient

from app.database import create_database
from app.main import create_app


@pytest.fixture
def client(tmp_path):
    database = create_database(f"sqlite:///{tmp_path / 'ledger-test.db'}")
    app = create_app(database)
    with TestClient(app) as test_client:
        yield test_client


def mapping_json():
    return '{"date":"Date","description":"Description","amount":"Amount"}'


def test_dashboard_range_is_inclusive_and_largest_expenses_are_ranked(client):
    rows = [
        ("2026-11-01", "Start income", 100000, "income"),
        ("2026-11-30", "End income", 50000, "income"),
        ("2026-11-01", "Start expense", -10000, "expense"),
        ("2026-11-30", "End expense A", -5000, "expense"),
        ("2026-11-15", "End expense B", -5000, "expense"),
        ("2026-11-20", "Refund", 2000, "refund"),
        ("2026-11-20", "Transfer", -90000, "transfer"),
        ("2026-10-31", "Outside expense", -99999, "expense"),
        ("2026-12-01", "Outside income", 999999, "income"),
    ]
    for day, description, cents, kind in rows:
        assert client.post("/api/transactions", json={
            "date": day, "description": description, "amount_cents": cents,
            "category": "Other", "kind": kind,
        }).status_code == 201
    result = client.get("/api/dashboard", params={
        "start_date": "2026-11-01", "end_date": "2026-11-30",
    }).json()
    assert result["income_cents"] == 150000
    assert result["expense_cents"] == 18000
    assert result["net_cash_flow_cents"] == 132000
    assert result["spending_by_category"] == [{"category": "Other", "amount_cents": 18000}]
    assert result["monthly_spending"] == [{"month": "2026-11", "amount_cents": 18000}]
    assert [row["description"] for row in result["largest_expenses"]] == [
        "Start expense", "End expense A", "End expense B",
    ]
    assert all("Outside" not in row["description"] for row in result["recent_transactions"])


@pytest.mark.parametrize("sort,descending", [("amount_asc", False), ("amount_desc", True)])
def test_tied_amounts_paginate_by_transaction_id(client, sort, descending):
    ids = []
    for index in range(29):
        response = client.post("/api/transactions", json={
            "date": "2026-11-25", "description": f"Fictional Cafe {index}",
            "amount_cents": -500, "category": "Other",
        })
        assert response.status_code == 201
        ids.append(response.json()["id"])
    query = {
        "sort": sort, "category": "Other", "search": "Cafe",
        "start_date": "2026-11-25", "end_date": "2026-11-25",
    }
    first = client.get("/api/transactions", params={**query, "page": 1}).json()
    second = client.get("/api/transactions", params={**query, "page": 2}).json()
    assert first["total"] == second["total"] == 29
    actual_ids = [row["id"] for row in first["items"] + second["items"]]
    assert actual_ids == sorted(ids, reverse=descending)


def test_import_preview_and_commit_are_idempotent(client):
    csv_bytes = b"Date,Description,Amount\n2026-11-01,CAMPUS CAFE,8.75\n"
    preview = client.post(
        "/api/imports/preview",
        files={"file": ("transactions.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"mapping": mapping_json(), "positive_is": "debit"},
    )
    assert preview.status_code == 200
    assert preview.json()["rows"][0]["amount_cents"] == -875

    def commit():
        return client.post(
            "/api/imports/commit",
            files={"file": ("transactions.csv", io.BytesIO(csv_bytes), "text/csv")},
            data={
                "mapping": mapping_json(),
                "positive_is": "debit",
                "idempotency_key": "bank-export-1",
            },
        )

    first = commit()
    second = commit()
    assert first.status_code == 201
    assert first.json()["imported_count"] == 1
    assert second.status_code == 200
    assert second.json()["imported_count"] == 1
    assert second.json()["already_processed"] is True
    assert client.get("/api/transactions").json()["total"] == 1


def test_import_commit_rejects_a_file_with_zero_importable_rows(client):
    csv_bytes = b"Date,Description,Amount\n"

    response = client.post(
        "/api/imports/commit",
        files={"file": ("empty-export.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={
            "mapping": mapping_json(),
            "positive_is": "debit",
            "idempotency_key": "empty-export-1",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "The CSV contains no importable rows"
    assert client.get("/api/transactions").json()["total"] == 0


def test_manual_transaction_can_be_edited_and_filtered(client):
    created = client.post(
        "/api/transactions",
        json={
            "date": "2026-11-08",
            "description": "Campus bookstore",
            "amount_cents": -3250,
            "category": "Education",
            "account": "Checking",
        },
    )
    assert created.status_code == 201
    transaction_id = created.json()["id"]

    updated = client.patch(
        f"/api/transactions/{transaction_id}",
        json={"notes": "Course materials", "category": "Shopping"},
    )
    assert updated.status_code == 200
    assert updated.json()["notes"] == "Course materials"
    assert updated.json()["category"] == "Shopping"

    filtered = client.get(
        "/api/transactions", params={"search": "bookstore", "category": "Shopping"}
    )
    assert filtered.json()["total"] == 1


def test_dashboard_excludes_transfers_and_treats_refund_as_expense_reduction(client):
    records = [
        ("Paycheck", 100_00, "Income", "income"),
        ("Groceries", -40_00, "Groceries", "expense"),
        ("Grocery refund", 10_00, "Groceries", "refund"),
        ("Move to savings", -25_00, "Transfers", "transfer"),
    ]
    for description, cents, category, kind in records:
        response = client.post(
            "/api/transactions",
            json={
                "date": "2026-11-08",
                "description": description,
                "amount_cents": cents,
                "category": category,
                "kind": kind,
            },
        )
        assert response.status_code == 201

    dashboard = client.get("/api/dashboard").json()
    assert dashboard["income_cents"] == 100_00
    assert dashboard["expense_cents"] == 30_00
    assert dashboard["net_cash_flow_cents"] == 70_00


def test_demo_data_is_real_persisted_data_and_can_be_deleted(client):
    loaded = client.post("/api/demo")
    assert loaded.status_code == 201
    assert loaded.json()["created"] > 8
    assert client.get("/api/transactions").json()["total"] == loaded.json()["created"]

    deleted = client.delete("/api/settings/data")
    assert deleted.status_code == 204
    assert client.get("/api/transactions").json()["total"] == 0


def test_api_rejects_zero_value_transaction(client):
    response = client.post(
        "/api/transactions",
        json={"date": "2026-11-08", "description": "Nothing", "amount_cents": 0},
    )
    assert response.status_code == 422
