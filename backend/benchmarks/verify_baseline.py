"""Functional API audit; every database is temporary and every input fictional."""

import argparse
import csv
import io
import json
import tempfile
from pathlib import Path

from sqlalchemy import func, select

from app.models import ImportBatch, Transaction
from benchmarks.api import api_client, assert_totals, require, upload


def counts(database):
    with database.session_factory() as session:
        return {
            "transactions": session.scalar(select(func.count(Transaction.id))),
            "import_batches": session.scalar(select(func.count(ImportBatch.id))),
        }


def verify_imports(directory):
    mapping = {
        "date": "Date",
        "description": "Merchant, label",
        "debit": "Debit",
        "credit": "Credit",
        "account": "Account",
    }
    content = (
        '\ufeffDate,"Merchant, label",Debit,Credit,Account\n'
        "2026-11-25,Fictional Cafe,12.34,,Fictional checking\n"
        "2026-11-25,Fictional Cafe,12.34,,Fictional checking\n"
        "2026-11-25,Fictional Pay,,1200.00,Fictional checking\n"
    ).encode()
    invalid = content.replace(b"2026-11-25", b"invalid-date", 1)
    with api_client(directory / "imports.db", raise_server_exceptions=False) as (client, database):
        preview = require(upload(client, "preview", invalid, mapping=mapping))
        assert preview["errors"][0]["row_number"] == 2
        assert preview["errors"][0]["field"] == "date"
        assert counts(database) == {"transactions": 0, "import_batches": 0}
        invalid_commit = upload(client, "commit", invalid, mapping=mapping)
        assert invalid_commit.status_code == 422
        detail = invalid_commit.json()["detail"]
        assert detail == {
            "message": "Correct invalid rows before importing",
            "errors": preview["errors"],
        }
        assert counts(database) == {"transactions": 0, "import_batches": 0}
        valid = require(upload(client, "preview", content, mapping=mapping))
        cents = [r["amount_cents"] for r in valid["rows"]]
        assert cents == [-1234, -1234, 120000]
        require(upload(client, "commit", content, mapping=mapping), 201)
        before = counts(database)
        retry = require(upload(client, "commit", content, key="fictional-new-key", mapping=mapping))
        assert retry == {"imported_count": 3, "already_processed": True}
        assert counts(database) == before
        overlap = (
            b"Date,Description,Amount,Account\n"
            b"2026-11-25,Fictional Cafe,12.34,Fictional checking\n"
            b"2026-11-26,Fictional Salary,-1000.00,Fictional checking\n"
        )
        require(
            upload(client, "commit", overlap, key="fictional-overlap", positive_is="debit"), 201
        )
        rows = require(client.get("/api/transactions", params={"page_size": 100}))["items"]
        assert sum(r["description"] == "Fictional Cafe" for r in rows) == 3
        assert counts(database) == {"transactions": 5, "import_batches": 2}
        with database.session_factory() as session:
            provenance = [
                (t.import_batch_id, t.source_row)
                for t in session.scalars(select(Transaction).order_by(Transaction.id)).all()
            ]
        assert provenance == [(1, 2), (1, 3), (1, 4), (2, 2), (2, 3)]
        return {
            "invalid_preview_errors": preview["errors"],
            "invalid_commit_status": invalid_commit.status_code,
            "invalid_commit_detail": detail,
            "writes_after_invalid_preview_and_commit": 0,
            "separate_mode_cents": cents,
            "identical_retry_response": retry,
            "identical_retry_row_delta": 0,
            "same_statement_identical_purchases": 2,
            "different_statement_overlap_adds": 2,
            "overlapping_purchase_count": 3,
            "final_counts": counts(database),
            "batch_and_source_rows": provenance,
        }


def verify_accounting(directory):
    entries = [
        ("Fictional Salary", 100000, "income", "Income"),
        ("Fictional Cafe", -10000, "expense", "Food and dining"),
        ("Fictional Grocer", -5000, "expense", "Groceries"),
        ("Fictional Cafe refund", 2000, "refund", "Food and dining"),
        ("Fictional transfer", -30000, "transfer", "Transfers"),
        ("Fictional Pay", 120000, "needs_review", "Other"),
    ]
    with api_client(directory / "accounting.db") as (client, _):
        for description, cents, kind, category in entries:
            require(
                client.post(
                    "/api/transactions",
                    json={
                        "date": "2026-11-25",
                        "description": description,
                        "amount_cents": cents,
                        "kind": kind,
                        "category": category,
                    },
                ),
                201,
            )
        expected = {
            "income_cents": 100000,
            "expense_cents": 13000,
            "net_cash_flow_cents": 87000,
            "unresolved_credit_count": 1,
            "unresolved_credit_cents": 120000,
        }
        observed = assert_totals(client, expected)
        assert require(client.get("/api/dashboard"))["spending_by_category"] == [
            {"category": "Food and dining", "amount_cents": 8000},
            {"category": "Groceries", "amount_cents": 5000},
        ]
        return {"fixture": entries, "expected": expected, "observed": observed}


def verify_walkthrough(directory):
    content = (
        Path(__file__).resolve().parents[2] / "sample-data/portfolio-credit-review.csv"
    ).read_bytes()
    with api_client(directory / "walkthrough.db") as (client, _):
        require(upload(client, "commit", content, positive_is="debit"), 201)
        before = assert_totals(
            client,
            {
                "income_cents": 100000,
                "expense_cents": 5000,
                "net_cash_flow_cents": 95000,
                "unresolved_credit_count": 1,
                "unresolved_credit_cents": 120000,
            },
        )
        review = require(client.get("/api/transactions", params={"needs_review": True}))
        assert review["total"] == 1
        record = review["items"][0]
        require(
            client.patch(f"/api/transactions/{record['id']}", json={"notes": "Fictional audit"})
        )
        assert_totals(client, before)
        require(client.patch(f"/api/transactions/{record['id']}", json={"kind": "income"}))
        after = assert_totals(
            client,
            {
                **before,
                "income_cents": 220000,
                "net_cash_flow_cents": 215000,
                "unresolved_credit_count": 0,
                "unresolved_credit_cents": 0,
            },
        )
        exported = client.get("/api/transactions/export")
        assert exported.status_code == 200
        exported_rows = list(csv.DictReader(io.StringIO(exported.text)))
        assert len(exported_rows) == 3
        assert sorted(r["amount"] for r in exported_rows) == ["-50.00", "1000.00", "1200.00"]
    with api_client(directory / "walkthrough.db") as (client, _):
        assert_totals(client, after)
    return {
        "before": before,
        "after": after,
        "income_delta_cents": 120000,
        "unrelated_edit_preserved_review": True,
        "reopen_persisted": True,
        "exported_rows": 3,
    }


def diagnose_cross_category_refund(directory):
    with api_client(directory / "refund-diagnostic.db") as (client, _):
        for cents, kind, category in [
            (-1000, "expense", "Food and dining"),
            (1500, "refund", "Groceries"),
        ]:
            require(
                client.post(
                    "/api/transactions",
                    json={
                        "date": "2026-11-25",
                        "description": "Fictional refund diagnostic",
                        "amount_cents": cents,
                        "kind": kind,
                        "category": category,
                    },
                ),
                201,
            )
        dashboard = require(client.get("/api/dashboard"))
        assert dashboard["expense_cents"] == 0
        assert sum(x["amount_cents"] for x in dashboard["spending_by_category"]) == 1000
        return {
            "input": [[-1000, "expense", "Food and dining"], [1500, "refund", "Groceries"]],
            "raw_net_spend_cents": -500,
            "observed_clamped_expense_cents": 0,
            "observed_category_sum_cents": 1000,
            "limitation": "Per-category positive clamping does not reconcile to headline",
        }


def verify():
    with tempfile.TemporaryDirectory(prefix="ledger-fictional-audit-") as scratch:
        directory = Path(scratch)
        return {
            "imports": verify_imports(directory),
            "accounting": verify_accounting(directory),
            "walkthrough": verify_walkthrough(directory),
            "refund_diagnostic": diagnose_cross_category_refund(directory),
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(verify(), indent=2) + "\n")
    print("Fictional baseline assertions passed; accounting limitation recorded")


if __name__ == "__main__":
    main()
