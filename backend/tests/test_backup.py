import hashlib
import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, text

from app.database import create_database
from app.main import create_app

BACKUP = "/api/settings/backup"
PREVIEW = "/api/settings/restore/preview"
RESTORE = "/api/settings/restore"
CSV = b"date,description,amount\n2026-11-25,Fictional credit,123.47\n"


@pytest.fixture
def ledgers(tmp_path):
    source = create_database(f"sqlite:///{tmp_path / 'source.sqlite'}")
    destination = create_database(f"sqlite:///{tmp_path / 'destination.sqlite'}")
    with TestClient(create_app(source)) as src, TestClient(create_app(destination)) as dst:
        yield src, dst, source, destination
    source.engine.dispose()
    destination.engine.dispose()


def transaction(client, description, cents, date="2026-11-20", **fields):
    r = client.post(
        "/api/transactions",
        json={
            "date": date,
            "description": description,
            "amount_cents": cents,
            **fields,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def import_csv(client, key, content=CSV):
    return client.post(
        "/api/imports/commit",
        data={
            "idempotency_key": key,
            "mapping": json.dumps(
                {"date": "date", "description": "description", "amount": "amount"}
            ),
        },
        files={"file": ("fictional.csv", content, "text/csv")},
    )


def download(client):
    r = client.get(BACKUP)
    assert r.status_code == 200, r.text
    assert 'attachment; filename="ledger-backup-' in r.headers["content-disposition"]
    assert r.headers["cache-control"] == "no-store"
    return r.content


def upload(client, endpoint, content, **form):
    return client.post(
        endpoint, data=form, files={"file": ("fictional-backup.json", content, "application/json")}
    )


def restore(client, content, sha=None):
    return upload(client, RESTORE, content, sha256=sha or hashlib.sha256(content).hexdigest())


def test_backup_round_trip_preserves_history_relationships_and_exact_credits(ledgers):
    src, dst, db, _ = ledgers
    assert src.post("/api/categories", json={"name": "Fictional supplies"}).status_code == 201
    assert (
        src.post(
            "/api/merchant-rules",
            json={
                "merchant": "Fictional Office",
                "category": "Fictional supplies",
            },
        ).status_code
        == 201
    )
    assert import_csv(src, "fictional-first-import").status_code == 201
    assert (
        import_csv(src, "fictional-deleted-import", CSV.replace(b"123.47", b"19.99")).status_code
        == 201
    )
    deleted = src.get("/api/transactions").json()["items"][0]["id"]
    assert src.delete(f"/api/transactions/{deleted}").status_code == 204
    for day in ("2026-08-05", "2026-09-05", "2026-10-05"):
        transaction(src, "Fictional Stream", -1599, date=day)
    assert (
        src.post(
            "/api/insights/recurring/review",
            json={
                "merchant": "Fictional Stream",
                "decision": "reviewed",
                "expected_amount_cents": -1999,
                "cadence": "quarterly",
            },
        ).status_code
        == 200
    )
    a = transaction(src, "Fictional Office", -1087, account="Demo verifying")
    b = transaction(src, "Fictional Office", -1087, account="Demo verifying")
    assert (
        src.post("/api/insights/duplicates/dismiss", json={"transaction_ids": [b, a]}).status_code
        == 200
    )
    transaction(src, "Fictional refund", 36, kind="refund", category="Fictional supplies")
    transaction(src, "Fictional explicit expense credit", 2, kind="expense")
    legacy = transaction(
        src, "Fictional legacy credit", 1, kind="expense", category="Legacy category"
    )
    with db.engine.begin() as conn:
        conn.execute(
            text("UPDATE transactions SET kind_confirmed = 0 WHERE id = :id"), {"id": legacy}
        )

    content = download(src)
    assert json.loads(content)["version"] == 1
    before = download(dst)
    preview = upload(dst, PREVIEW, content)
    assert preview.status_code == 200, preview.text
    assert preview.json()["counts"] == {
        "transactions": 9,
        "custom_categories": 1,
        "merchant_rules": 1,
        "import_batches": 2,
        "recurring_reviews": 1,
        "duplicate_reviews": 1,
    }
    assert download(dst) == before
    r = restore(dst, content, preview.json()["sha256"])
    assert r.status_code == 204, r.text
    assert json.loads(download(dst)) == json.loads(content)
    for original, new_key in [
        (CSV, "fictional-retry"),
        (CSV.replace(b"123.47", b"19.99"), "deleted-retry"),
    ]:
        retry = import_csv(dst, new_key, original)
        assert retry.status_code == 200, retry.text
        assert retry.json() == {"imported_count": 1, "already_processed": True}
    assert dst.get("/api/dashboard").json() == src.get("/api/dashboard").json()
    overlap = import_csv(dst, "fictional-overlap", CSV + b"2026-11-26,Fictional shop,-1.01\n")
    assert overlap.status_code == 201 and overlap.json()["imported_count"] == 2
    statuses = dst.get("/api/insights/recurring").json()
    assert statuses[0]["frequency"] == "quarterly" and statuses[0]["typical_amount_cents"] == -1999
    duplicates = dst.get("/api/insights/duplicates?include_dismissed=true").json()
    assert next(item for item in duplicates if item["transaction_ids"] == [a, b])["dismissed"]
    review = dst.get("/api/transactions?needs_review=true").json()["items"]
    assert {item["amount_cents"] for item in review} == {12347, 1}
    assert b"0.36,Fictional supplies,refund" in dst.get("/api/transactions/export").content


@pytest.mark.parametrize("defect", ["json", "version", "integer", "kind", "id", "reference"])
def test_invalid_backup_leaves_destination_untouched(ledgers, defect):
    src, dst, *_ = ledgers
    assert import_csv(src, "fictional-first-import").status_code == 201
    before = download(dst)
    backup = json.loads(download(src))
    row = backup["transactions"][0]
    if defect == "version":
        backup["version"] = 9
    if defect == "integer":
        row["amount_cents"] = 123.5
    if defect == "kind":
        row["kind"] = "fictional-kind"
    if defect == "id":
        backup["transactions"].append(row)
    if defect == "reference":
        row["import_batch_id"] = 111
    content = b"{" if defect == "json" else json.dumps(backup).encode()
    preview = upload(dst, PREVIEW, content)
    assert preview.status_code == 422, preview.text
    assert ("version" if defect == "version" else "backup") in preview.json()["detail"].lower()
    assert restore(dst, content).status_code == 422
    assert download(dst) == before


def test_database_populated_after_preview_is_rejected(ledgers):
    src, dst, *_ = ledgers
    transaction(src, "Fictional backup purchase", -103)
    content = download(src)
    assert upload(dst, PREVIEW, content).status_code == 200
    assert dst.post("/api/categories", json={"name": "Fictional destination"}).status_code == 201
    before = download(dst)
    r = restore(dst, content)
    assert r.status_code == 409 and "empty" in r.json()["detail"].lower()
    assert download(dst) == before


def test_import_history_alone_blocks_restore(ledgers):
    src, dst, *_ = ledgers
    transaction(src, "Fictional source purchase", -103)
    assert import_csv(dst, "fictional-destination-import").status_code == 201
    row = dst.get("/api/transactions").json()["items"][0]
    assert dst.delete(f"/api/transactions/{row['id']}").status_code == 204
    before = download(dst)
    assert json.loads(before)["transactions"] == []
    assert restore(dst, download(src)).status_code == 409
    assert download(dst) == before


def test_signed_cents_round_trip_above_javascript_integer_precision(ledgers):
    src, dst, *_ = ledgers
    amounts = [-(2**63), 2**63 - 1]
    transaction(src, "Fictional large debit", amounts[0], kind="transfer")
    transaction(src, "Fictional large credit", amounts[1], kind="transfer")
    contents = download(src)
    assert [row["amount_cents"] for row in json.loads(contents)["transactions"]] == amounts
    assert restore(dst, contents).status_code == 204
    assert download(dst) == contents


def test_duplicate_review_references_must_exist(ledgers):
    src, dst, *_ = ledgers
    first = transaction(src, "Fictional duplicate", -103)
    second = transaction(src, "Fictional duplicate", -103)
    r = src.post("/api/insights/duplicates/dismiss", json={"transaction_ids": [first, second]})
    assert r.status_code == 200
    backup = json.loads(download(src))
    backup["transactions"].pop()
    before = download(dst)
    r = restore(dst, json.dumps(backup).encode())
    assert r.status_code == 422
    assert "missing transaction" in r.json()["detail"]
    assert download(dst) == before


def test_preview_fingerprint_is_bound_to_the_confirmed_file(ledgers):
    src, dst, *_ = ledgers
    content = download(src)
    preview = upload(dst, PREVIEW, content).json()
    transaction(src, "Fictional added purchase", -103)
    different_content = download(src)
    before = download(dst)
    assert restore(dst, different_content, preview["sha256"]).status_code == 409
    assert download(dst) == before


def test_failure_after_inserting_import_history_rolls_back_everything(ledgers):
    src, dst, _, destination_db = ledgers
    assert import_csv(src, "fictional-first-import").status_code == 201
    content = download(src)
    before = download(dst)
    with destination_db.engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TRIGGER reject_restore BEFORE INSERT ON transactions "
                "BEGIN SELECT RAISE(ABORT, 'fictional write failure'); END"
            )
        )
    assert restore(dst, content).status_code == 500
    assert download(dst) == before
    with destination_db.engine.begin() as conn:
        conn.execute(text("DROP TRIGGER reject_restore"))
    assert restore(dst, content).status_code == 204


def test_two_concurrent_restores_cannot_both_pass_empty_check(ledgers):
    src, dst, *_ = ledgers
    transaction(src, "Fictional concurrent purchase", -103)
    content = download(src)
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(lambda _: restore(dst, content).status_code, range(2)))
    assert sorted(statuses) == [204, 409]
    assert download(dst) == content


def test_backup_pins_one_snapshot_across_tables(ledgers):
    src, _, db, _ = ledgers
    assert import_csv(src, "fictional-first-import").status_code == 201
    with db.engine.connect() as conn:
        assert conn.exec_driver_sql("PRAGMA journal_mode=WAL").scalar() == "wal"
    before = download(src)
    changed = False

    def write_after_first_read(conn, cursor, statement, *args):
        nonlocal changed
        if not changed and statement.startswith("SELECT"):
            changed = True
            assert src.delete("/api/settings/data").status_code == 204

    event.listen(db.engine, "after_cursor_execute", write_after_first_read)
    try:
        assert download(src) == before
    finally:
        event.remove(db.engine, "after_cursor_execute", write_after_first_read)
    assert changed
    assert json.loads(download(src))["transactions"] == []


def test_round_trip_preserves_review_for_empty_normalized_merchant(ledgers):
    src, dst, *_ = ledgers
    for day in ("2026-08-05", "2026-09-05", "2026-10-05"):
        transaction(src, "!", -103, date=day, notes="Fictional punctuation-only description")
    r = src.post("/api/insights/recurring/review", json={"merchant": "!", "decision": "dismissed"})
    assert r.status_code == 200
    backup = download(src)
    assert json.loads(backup)["recurring_reviews"][0]["merchant"] == ""
    assert restore(dst, backup).status_code == 204
    assert download(dst) == backup
