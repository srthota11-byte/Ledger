import sqlite3

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.database import create_database
from app.main import create_app


@pytest.fixture
def database(tmp_path):
    return create_database(f"sqlite:///{tmp_path / 'reviews.db'}")


@pytest.fixture
def client(database):
    with TestClient(create_app(database)) as test_client:
        yield test_client


def create_transaction(
    client,
    day,
    description="Fictional Stream",
    amount=-1599,
    account="Fictional checking",
):
    response = client.post(
        "/api/transactions",
        json={
            "date": day,
            "description": description,
            "amount_cents": amount,
            "account": account,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def create_monthly_pattern(client):
    return [
        create_transaction(client, "2026-08-05"),
        create_transaction(client, "2026-09-05"),
        create_transaction(client, "2026-10-05"),
    ]


def create_duplicate_pair(client, description="Fictional Cafe"):
    return [
        create_transaction(client, "2026-11-20", description, -875),
        create_transaction(client, "2026-11-20", description, -875),
    ]


def review_recurring(client, **overrides):
    payload = {"merchant": "FICTIONAL STREAM", "decision": "recurring", **overrides}
    return client.post("/api/insights/recurring/review", json=payload)


def test_recurring_override_persists_and_new_observation_updates_evidence(tmp_path):
    path = tmp_path / "persistent-reviews.db"
    database = create_database(f"sqlite:///{path}")
    with TestClient(create_app(database)) as client:
        create_monthly_pattern(client)
        reviewed = review_recurring(
            client,
            decision="reviewed",
            expected_amount_cents=-1999,
            cadence="quarterly",
        )
        assert reviewed.status_code == 200, reviewed.text
        assert reviewed.json()["next_expected"] == "2027-01-05"
    database.engine.dispose()

    reopened = create_database(f"sqlite:///{path}")
    with TestClient(create_app(reopened)) as client:
        persisted = client.get("/api/insights/recurring").json()[0]
        assert persisted["review_status"] == "reviewed"
        assert persisted["typical_amount_cents"] == -1999
        assert persisted["frequency"] == "quarterly"
        assert persisted["amount_overridden"] is True
        assert persisted["cadence_overridden"] is True

        create_transaction(client, "2026-11-05")
        updated = client.get("/api/insights/recurring").json()[0]
        assert updated["review_status"] == "reviewed"
        assert updated["last_observed"] == "2026-11-05"
        assert updated["next_expected"] == "2027-02-05"
        assert updated["occurrences"] == 4
        assert "4 similar charges" in updated["evidence"]


def test_recurring_dismissal_is_hidden_restorable_and_idempotent(client, database):
    create_monthly_pattern(client)

    first = review_recurring(client, decision="dismissed")
    second = review_recurring(client, decision="dismissed")

    assert first.status_code == 200
    assert second.status_code == 200
    assert client.get("/api/insights/recurring").json() == []
    dismissed = client.get(
        "/api/insights/recurring", params={"include_dismissed": True}
    ).json()
    assert dismissed[0]["review_status"] == "dismissed"
    with database.engine.connect() as connection:
        count = connection.execute(text("SELECT COUNT(*) FROM recurring_reviews")).scalar_one()
    assert count == 1

    reset = client.post(
        "/api/insights/recurring/reset", json={"merchant": "FICTIONAL STREAM"}
    )
    assert reset.status_code == 200
    restored = client.get("/api/insights/recurring").json()[0]
    assert restored["review_status"] == "pending"
    assert restored["typical_amount_cents"] == -1599
    assert restored["frequency"] == "monthly"
    assert restored["amount_overridden"] is False


def test_recurring_override_rejects_non_expense_amount(client):
    create_monthly_pattern(client)

    response = review_recurring(
        client,
        decision="reviewed",
        expected_amount_cents=1999,
    )

    assert response.status_code == 422
    assert "negative cents" in response.text


def test_recurring_decision_survives_temporary_detector_disqualification(client, database):
    transactions = create_monthly_pattern(client)
    assert review_recurring(client).status_code == 200

    changed = client.patch(
        f"/api/transactions/{transactions[1]['id']}", json={"amount_cents": -9999}
    )
    assert changed.status_code == 200
    assert client.get("/api/insights/recurring").json() == []
    with database.engine.connect() as connection:
        count = connection.execute(text("SELECT COUNT(*) FROM recurring_reviews")).scalar_one()
    assert count == 1

    restored = client.patch(
        f"/api/transactions/{transactions[1]['id']}", json={"amount_cents": -1599}
    )
    assert restored.status_code == 200
    assert client.get("/api/insights/recurring").json()[0]["review_status"] == "recurring"


def test_duplicate_pair_order_is_canonical_and_other_pairs_stay_active(client, database):
    first, second = create_duplicate_pair(client)
    third = create_transaction(client, "2026-11-20", "Fictional Cafe", -875)

    dismissed = client.post(
        "/api/insights/duplicates/dismiss",
        json={"transaction_ids": [second["id"], first["id"]]},
    )
    repeated = client.post(
        "/api/insights/duplicates/dismiss",
        json={"transaction_ids": [first["id"], second["id"]]},
    )

    assert dismissed.status_code == 200, dismissed.text
    assert repeated.status_code == 200
    assert dismissed.json()["transaction_ids"] == [first["id"], second["id"]]
    active_pairs = {
        tuple(item["transaction_ids"])
        for item in client.get("/api/insights/duplicates").json()
    }
    assert active_pairs == {
        (first["id"], third["id"]),
        (second["id"], third["id"]),
    }
    with database.engine.connect() as connection:
        count = connection.execute(text("SELECT COUNT(*) FROM duplicate_reviews")).scalar_one()
    assert count == 1

    all_pairs = client.get(
        "/api/insights/duplicates", params={"include_dismissed": True}
    ).json()
    assert sum(item["dismissed"] for item in all_pairs) == 1


def test_duplicate_restore_accepts_reversed_order(client):
    first, second = create_duplicate_pair(client)
    assert client.post(
        "/api/insights/duplicates/dismiss",
        json={"transaction_ids": [first["id"], second["id"]]},
    ).status_code == 200

    restored = client.post(
        "/api/insights/duplicates/restore",
        json={"transaction_ids": [second["id"], first["id"]]},
    )

    assert restored.status_code == 200
    assert len(client.get("/api/insights/duplicates").json()) == 1


def test_duplicate_dismissal_is_invalidated_by_relevant_edit(client, database):
    first, second = create_duplicate_pair(client)
    assert client.post(
        "/api/insights/duplicates/dismiss",
        json={"transaction_ids": [first["id"], second["id"]]},
    ).status_code == 200

    changed = client.patch(
        f"/api/transactions/{second['id']}", json={"description": "Different Cafe"}
    )
    assert changed.status_code == 200
    with database.engine.connect() as connection:
        count = connection.execute(text("SELECT COUNT(*) FROM duplicate_reviews")).scalar_one()
    assert count == 0

    client.patch(
        f"/api/transactions/{second['id']}", json={"description": "Fictional Cafe"}
    )
    candidates = client.get("/api/insights/duplicates").json()
    assert len(candidates) == 1
    assert candidates[0]["dismissed"] is False


def test_duplicate_comparison_and_mutations_handle_missing_or_stale_records(client):
    first, second = create_duplicate_pair(client)
    compared = client.get(
        "/api/insights/duplicates/compare",
        params={"left_id": first["id"], "right_id": second["id"]},
    )
    assert compared.status_code == 200
    assert [record["description"] for record in compared.json()["records"]] == [
        "Fictional Cafe",
        "Fictional Cafe",
    ]

    assert client.delete(f"/api/transactions/{second['id']}").status_code == 204
    missing = client.get(
        "/api/insights/duplicates/compare",
        params={"left_id": first["id"], "right_id": second["id"]},
    )
    missing_dismiss = client.post(
        "/api/insights/duplicates/dismiss",
        json={"transaction_ids": [first["id"], second["id"]]},
    )
    assert missing.status_code == 404
    assert missing_dismiss.status_code == 404

    replacement = create_transaction(client, "2026-11-21", "Not a duplicate", -500)
    stale = client.post(
        "/api/insights/duplicates/dismiss",
        json={"transaction_ids": [first["id"], replacement["id"]]},
    )
    assert stale.status_code == 409
    assert "current duplicate candidate" in stale.text


def test_previous_database_starts_and_delete_all_clears_reviews(tmp_path):
    path = tmp_path / "previous.db"
    with sqlite3.connect(path) as connection:
        connection.executescript(
            """
            CREATE TABLE import_batches (
                id INTEGER PRIMARY KEY, idempotency_key VARCHAR(128) UNIQUE,
                source_hash VARCHAR(64) UNIQUE, imported_count INTEGER NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE transactions (
                id INTEGER PRIMARY KEY, date DATE NOT NULL,
                description VARCHAR(500) NOT NULL,
                merchant_normalized VARCHAR(250) NOT NULL,
                amount_cents INTEGER NOT NULL, category VARCHAR(80) NOT NULL,
                kind VARCHAR(20) NOT NULL, account VARCHAR(120), notes TEXT,
                import_batch_id INTEGER, source_row INTEGER,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE merchant_rules (
                id INTEGER PRIMARY KEY, pattern VARCHAR(200) UNIQUE NOT NULL,
                category VARCHAR(80) NOT NULL
            );
            CREATE TABLE custom_categories (
                id INTEGER PRIMARY KEY, name VARCHAR(80) NOT NULL,
                normalized_name VARCHAR(80) UNIQUE NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            """
        )

    database = create_database(f"sqlite:///{path}")
    with TestClient(create_app(database)) as client:
        create_monthly_pattern(client)
        assert review_recurring(client).status_code == 200
        create_duplicate_pair(client)
        pair = client.get("/api/insights/duplicates").json()[0]["transaction_ids"]
        assert client.post(
            "/api/insights/duplicates/dismiss", json={"transaction_ids": pair}
        ).status_code == 200

        assert client.delete("/api/settings/data").status_code == 204

    with database.engine.connect() as connection:
        recurring_count = connection.execute(
            text("SELECT COUNT(*) FROM recurring_reviews")
        ).scalar_one()
        duplicate_count = connection.execute(
            text("SELECT COUNT(*) FROM duplicate_reviews")
        ).scalar_one()
    assert recurring_count == 0
    assert duplicate_count == 0
