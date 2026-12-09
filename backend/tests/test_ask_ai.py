import json
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.database import create_database
from app.main import create_app

FIRST = {"start_date": "2026-11-01", "end_date": "2026-11-30"}
SECOND = {"start_date": "2026-12-01", "end_date": "2026-12-07"}
QUESTION = "Show spending by category from 2026-11-01 to 2026-11-30"


@pytest.fixture
def ledger(tmp_path):
    db = create_database(f"sqlite:///{tmp_path / 'ask-ai.sqlite'}")
    adapter = Mock()
    adapter.route.return_value = '{"operation":"category","topic":null}'
    with TestClient(create_app(db, ask_adapter=adapter)) as client:
        yield client, adapter, db
    db.engine.dispose()


def add(client, day, cents, kind, category="Fictional food"):
    r = client.post(
        "/api/transactions",
        json={
            "date": day,
            "description": "Fictional private description",
            "amount_cents": cents,
            "kind": kind,
            "category": category,
            "notes": "Fictional private note",
            "account": "Fictional private account",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def ask(client, question=QUESTION):
    return client.post("/api/ask-ai/question", json={"question": question})


def preset(client, operation="category", first=FIRST, second=None):
    return client.post(
        "/api/ask-ai/preset",
        json={
            "operation": operation,
            "first": first,
            "second": second,
        },
    )


def test_category_totals_reconcile_across_refund_only_category_and_date_boundaries(ledger):
    client, adapter, db = ledger
    add(client, "2026-10-31", -9999, "expense")
    add(client, "2026-11-01", -1234, "expense")
    add(client, "2026-11-30", -17, "expense")
    add(client, "2026-11-25", 500, "refund")
    add(client, "2026-11-25", -5, "refund")
    add(client, "2026-11-30", 1300, "refund", "Fictional apparel")
    add(client, "2026-11-30", 19, "transfer")
    add(client, "2026-11-30", -45, "transfer")
    add(client, "2026-11-30", 250, "needs_review")
    add(client, "2026-11-30", 1000, "income")
    add(client, "2026-11-30", 30, "expense")
    legacy = add(client, "2026-11-30", 4, "expense")
    with db.engine.begin() as conn:
        conn.execute(text("UPDATE transactions SET kind_confirmed=0 WHERE id=:id"), {"id": legacy})
    add(client, "2026-12-01", -88, "expense")
    response = ask(client)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["kind"] == "ledger"
    period = result["periods"][0]
    assert period["range"] == FIRST
    assert {
        k: period[k]
        for k in (
            "expenses_cents",
            "refunds_cents",
            "refund_reversals_cents",
            "net_spending_cents",
            "transfers_in_cents",
            "transfers_out_cents",
            "unresolved_credit_cents",
            "unresolved_credit_count",
        )
    } == {
        "expenses_cents": "1251",
        "refunds_cents": "1800",
        "refund_reversals_cents": "5",
        "net_spending_cents": "-544",
        "transfers_in_cents": "19",
        "transfers_out_cents": "45",
        "unresolved_credit_cents": "254",
        "unresolved_credit_count": 2,
    }
    assert period["excluded_activity_count"] == 2
    assert sum(int(x["net_spending_cents"]) for x in period["categories"]) == -544
    assert (
        next(x for x in period["categories"] if x["category"] == "Fictional apparel")[
            "net_spending_cents"
        ]
        == "-1300"
    )
    adapter.route.assert_called_once_with(QUESTION)
    assert "Fictional private" not in response.text
    assert preset(client).json() == result


def test_comparison_has_exact_deltas_from_the_two_validated_ranges(ledger):
    client, adapter, _ = ledger
    adapter.route.return_value = '{"operation":"compare","topic":null}'
    add(client, "2026-11-30", -105, "expense")
    add(client, "2026-12-01", -305, "expense")
    add(client, "2026-12-07", 310, "refund")
    add(client, "2026-12-08", -99999, "expense")
    result = ask(client, "Compare 2026-11-01 to 2026-11-30 with 2026-12-01 to 2026-12-07").json()
    assert result["kind"] == "ledger"
    assert result["operation"] == "compare"
    assert [p["range"] for p in result["periods"]] == [FIRST, SECOND]
    assert result["change"] == {"expenses_cents": "200", "net_spending_cents": "-110"}
    assert preset(client, "compare", FIRST, SECOND).json() == result


@pytest.mark.parametrize(
    "question",
    [
        "Show spending by category this month",
        "Show spending by category from 2026-11-30 to 2026-11-01",
        "Show spending by category from 2026-02-30 to 2026-03-01",
        "Show spending by category from 2026-11-01 to 2026-11-30 and 2026-12-02",
    ],
)
def test_invalid_or_missing_date_inputs_ask_for_clarification(ledger, question):
    client, _, _ = ledger
    result = ask(client, question).json()
    assert result["kind"] == "clarification"
    assert "YYYY-MM-DD" in result["message"]
    assert "periods" not in result


@pytest.mark.parametrize(
    "output",
    [
        '{"operation":"delete","topic":null}',
        '{"operation":"category","topic":null,"sql":"SELECT 1"}',
        '{"operation":"category","topic":"budget"}',
        '{"operation":"category","operation":"compare","topic":null}',
        '{"operation":"category"}',
        "not json",
    ],
)
def test_invalid_model_output_is_safe_and_presets_still_work(ledger, output):
    client, adapter, _ = ledger
    adapter.route.return_value = output
    problem = ask(client).json()
    assert problem["kind"] == "unavailable"
    assert problem["reason"] == "invalid_output"
    assert "preset" in problem["message"].lower()
    assert preset(client).json()["kind"] == "ledger"
    assert adapter.route.call_count == 1


def test_education_does_not_read_ledger_or_use_model_prose(ledger):
    from sqlalchemy import event

    client, adapter, db = ledger
    adapter.route.return_value = '{"operation":"education","topic":"compound_interest"}'

    def no_sql(*args):
        pytest.fail("Education must not query the database")

    with db.engine.connect():
        event.listen(db.engine, "before_cursor_execute", no_sql)
        try:
            result = ask(client, "What is compound interest?").json()
        finally:
            event.remove(db.engine, "before_cursor_execute", no_sql)
    assert result["kind"] == "education" and "interest" in result["message"]
    assert "periods" not in result


def test_llm_unavailable_does_not_disable_presets(ledger):
    from app.ask_ai import RuntimeUnavailable

    client, adapter, _ = ledger
    adapter.route.side_effect = RuntimeUnavailable
    problem = ask(client).json()
    assert problem["kind"] == "unavailable" and problem["reason"] == "runtime"
    assert preset(client).json()["kind"] == "ledger"
    assert adapter.route.call_count == 1


@pytest.mark.parametrize(
    "first,operation,second",
    [
        ({"start_date": "2026-12-01", "end_date": "2026-11-01"}, "category", None),
        ({"start_date": 1234, "end_date": "2026-11-01"}, "category", None),
        (FIRST, "compare", None),
        (FIRST, "delete", None),
        (FIRST, "category", SECOND),
    ],
)
def test_preset_input_is_validated_without_model(ledger, first, operation, second):
    client, adapter, _ = ledger
    assert preset(client, operation, first, second).status_code == 422
    adapter.route.assert_not_called()


def test_ollama_requests_have_no_database_context_and_require_pinned_identity(monkeypatch):
    from app.ask_ai import MODEL, MODEL_DIGEST, OllamaAdapter, RuntimeUnavailable

    adapter = OllamaAdapter()
    fake = Mock(
        side_effect=[
            {"models": [{"name": MODEL, "digest": MODEL_DIGEST}]},
            {
                "message": {"content": '{"operation":"category","topic":null}'},
                "done_reason": "stop",
            },
        ]
    )
    monkeypatch.setattr(adapter, "request", fake)
    assert json.loads(adapter.route(QUESTION))["operation"] == "category"
    payload = fake.call_args.args[1]
    assert payload["messages"][-1] == {"role": "user", "content": QUESTION}
    assert payload["format"]["additionalProperties"] is False
    assert payload["stream"] is False
    assert "tools" not in payload
    fake.reset_mock(side_effect=True)
    fake.return_value = {"models": [{"name": MODEL, "digest": "wrong-digest"}]}
    with pytest.raises(RuntimeUnavailable):
        adapter.route(QUESTION)
    assert fake.call_count == 1


def test_wire_totals_survive_javascript_integer_limits(ledger):
    client, _, _ = ledger
    add(client, "2026-11-03", -9007199254740993, "expense")
    add(client, "2026-11-04", 2, "refund")
    result = preset(client).json()["periods"][0]
    assert result["expenses_cents"] == "9007199254740993"
    assert result["net_spending_cents"] == "9007199254740991"
