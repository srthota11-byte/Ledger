"""API-boundary regression: row errors must be JSON and invalid files write nothing."""

import csv
import io

import pytest

from benchmarks.api import api_client, upload
from benchmarks.verify_baseline import counts


@pytest.mark.parametrize("separate", [False, True], ids=["signed", "debit-credit"])
@pytest.mark.parametrize("mixed", [False, True], ids=["invalid-only", "mixed-valid-invalid"])
def test_invalid_commit_has_json_row_errors_and_no_writes(tmp_path, separate, mixed):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    headers = (
        ["Date", "Description", "Debit", "Credit"]
        if separate
        else ["Date", "Description", "Amount"]
    )
    writer.writerow(headers)
    mapping = {"date": "Date", "description": "Description"}
    mapping.update({"debit": "Debit", "credit": "Credit"} if separate else {"amount": "Amount"})

    def row(day, description, amount):
        writer.writerow([day, description, amount, ""] if separate else [day, description, amount])

    if mixed:
        row("2026-11-25", "Fictional valid cafe", "5.25")
    row("not-a-date", "Fictional invalid date", "12.34")
    if mixed:
        row("2026-11-25", "Fictional invalid amount", "not-money")
    content = stream.getvalue().encode()
    with api_client(tmp_path / "fictional-validation.db", raise_server_exceptions=False) as (
        client,
        database,
    ):
        preview = upload(client, "preview", content, mapping=mapping)
        assert preview.status_code == 200
        assert len(preview.json()["rows"]) == (1 if mixed else 0)
        assert counts(database) == {"transactions": 0, "import_batches": 0}
        response = upload(
            client, "commit", content, mapping=mapping, key="phase01-fresh-validation-key"
        )
        assert response.status_code == 422
        assert response.headers["content-type"].startswith("application/json")
        detail = response.json()["detail"]
        assert detail["message"] == "Correct invalid rows before importing"
        assert detail["errors"] == preview.json()["errors"]
        assert [(error["row_number"], error["field"]) for error in detail["errors"]] == (
            [(3, "date"), (4, "amount")] if mixed else [(2, "date")]
        )
        assert detail["errors"][0]["message"] == (
            "Date does not match the selected or common formats"
        )
        if mixed:
            assert detail["errors"][1]["message"] == "Invalid amount: not-money"
        for error in detail["errors"]:
            assert set(error) == {"row_number", "field", "message"}
            assert isinstance(error["message"], str) and error["message"]
        assert counts(database) == {"transactions": 0, "import_batches": 0}
