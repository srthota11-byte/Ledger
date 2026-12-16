import json
from datetime import date
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, text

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


def test_budget_baseline_filters_confirmed_expenses_and_preserves_activity(ledger):
    client, adapter, db = ledger
    add(client, "2024-01-31", -999, "expense")
    add(client, "2024-02-01", -1234, "expense")
    add(client, "2024-02-29", -67, "expense")
    add(client, "2024-03-01", -999, "expense")
    unconfirmed = add(client, "2024-02-08", -600, "expense")
    with db.engine.begin() as conn:
        conn.execute(
            text("UPDATE transactions SET kind_confirmed=0 WHERE id=:id"),
            {"id": unconfirmed},
        )
    for kind, cents in [
        ("refund", 250), ("refund", -11), ("transfer", 370), ("transfer", -311),
        ("needs_review", 900), ("income", 200000),
    ]:
        add(client, "2024-02-10", cents, kind)

    response = client.post("/api/ask-ai/budget/baseline", json={"month": "2024-02"})
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert "Fictional private" not in response.text
    result = response.json()
    assert result["range"] == {"start_date": "2024-02-01", "end_date": "2024-02-29"}
    assert result["categories"] == [{
        "category": "Fictional food", "expenses_cents": "1301", "refunds_cents": "250",
        "refund_reversals_cents": "11", "net_spending_cents": "1062",
    }]
    assert result["unconfirmed_expenses_cents"] == "600"
    assert result["unconfirmed_expense_count"] == 1
    assert result["unresolved_credit_cents"] == "900"
    assert result["unresolved_credit_count"] == 1
    assert result["transfers_in_cents"] == "370"
    assert result["transfers_out_cents"] == "311"

    empty = client.post("/api/ask-ai/budget/baseline", json={"month": "2024-04"}).json()
    assert empty["categories"] == []
    assert empty["expenses_cents"] == "0"

    def reject_sql(*args):
        pytest.fail("Invalid baseline month must be rejected before SQL")

    event.listen(db.engine, "before_cursor_execute", reject_sql)
    try:
        for month in ("2024-2", "2024-13", "0000-02", date.today().isoformat()[:7], "9999-12"):
            invalid = client.post("/api/ask-ai/budget/baseline", json={"month": month})
            assert invalid.status_code == 422
    finally:
        event.remove(db.engine, "before_cursor_execute", reject_sql)
    adapter.route.assert_not_called()


def test_budget_calculation_is_exact_and_moves_dining_to_savings_without_sql(ledger):
    client, adapter, db = ledger
    payload = {
        "income_cents": "900719925474099302",
        "target_savings_cents": "900719925474099201",
        "limits": [{"category": "Dining", "limit_cents": "108"}],
        "scenario": {"category": "Dining", "move_cents": "19"},
    }

    def reject_sql(*args):
        pytest.fail("Budget calculation must never access the database")

    event.listen(db.engine, "before_cursor_execute", reject_sql)
    try:
        response = client.post("/api/ask-ai/budget/calculate", json=payload)
        assert response.status_code == 200, response.text
        assert response.headers["Cache-Control"] == "no-store"
        base, scenario = (response.json()[key] for key in ("base", "scenario"))
        assert base["spending_cents"] == "108"
        assert scenario["spending_cents"] == "89"
        assert scenario["limits"] == [{"category": "Dining", "limit_cents": "89"}]
        assert scenario["savings_cents"] == "900719925474099220"
        assert base["allocated_cents"] == scenario["allocated_cents"] == "900719925474099309"
        assert base["remaining_cents"] == scenario["remaining_cents"] == "-7"

        empty = client.post("/api/ask-ai/budget/calculate", json={
            **payload, "limits": [], "scenario": None,
        }).json()
        assert empty["base"]["remaining_cents"] == "101"
        assert empty["scenario"] is None
        for override in (
            {"target_savings_cents": "-1"},
            {"income_cents": 100},
            {"scenario": {"category": "Dining", "move_cents": "109"}},
            {"scenario": {"category": "Other", "move_cents": "19"}},
            {"limits": [*payload["limits"], {"category": "dining", "limit_cents": "19"}]},
        ):
            response = client.post("/api/ask-ai/budget/calculate", json={**payload, **override})
            assert response.status_code == 422
    finally:
        event.remove(db.engine, "before_cursor_execute", reject_sql)
    adapter.route.assert_not_called()


def test_fictional_demo_expenses_are_available_for_a_budget_baseline(ledger):
    client, adapter, _ = ledger
    assert client.post("/api/demo").status_code == 201
    response = client.post("/api/ask-ai/budget/baseline", json={"month": "2026-11"})
    assert response.status_code == 200
    assert response.json()["unconfirmed_expense_count"] == 0
    assert response.json()["expenses_cents"] == "23805"
    adapter.route.assert_not_called()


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


@pytest.mark.parametrize(
    ("operation", "question"),
    [
        (
            "category",
            "Linden fictional ledger: Category report: start could be 2031-06-01 or "
            "2031-06-04; no closing date was given.",
        ),
        (
            "category",
            "Yarrow fictional ledger: Category report: start could be 2032-06-02 or "
            "2032-06-05; no closing date was given.",
        ),
        (
            "category",
            "Show expenses from 2026-11-01. The statement was printed 2026-11-30.",
        ),
        (
            "category",
            "Is the range 2026-11-01 through 2026-11-30 or last month?",
        ),
        (
            "category",
            "Show spending: choose either 2026-11-01 to 2026-11-30 or 2026-12-01.",
        ),
        (
            "category",
            "Show spending from 2026-11-01 to 2026-11-30, or from 2026-12-01 to 2026-12-07.",
        ),
        (
            "category",
            "Show category spending since 2026-11-01 and before 2026-11-30.",
        ),
        (
            "category",
            "Maybe from 2026-11-01 to 2026-11-30 for category spending.",
        ),
        (
            "category",
            "Show spending from 2026-11-01 to 2026-11-30 but excluding the final day.",
        ),
        ("category", "Exclude the period from 2026-11-01 to 2026-11-30"),
        ("category", "Don’t show spending from 2026-11-01 to 2026-11-30"),
        ("category", "Show spending outside the period from 2026-11-01 to 2026-11-30."),
        ("category", "Leave out spending between 2026-11-01 and 2026-11-30."),
        (
            "category",
            "Provided the import is complete, show spending from 2026-11-01 to 2026-11-30.",
        ),
        ("category", "The statement spans from 2026-11-01 to 2026-11-30."),
        ("category", "How much did I spend on condition that 2026-11-01 to 2026-11-30?"),
        ("category", "Show appointment availability from 2026-11-01 to 2026-11-30."),
        (
            "compare",
            "Compare spending outside 2026-11-01 to 2026-11-30 with 2026-12-01 to 2026-12-07.",
        ),
        (
            "compare",
            "Do not compare spending from 2026-11-01 to 2026-11-30 with 2026-12-01 to 2026-12-07.",
        ),
        (
            "category",
            "Show spending. Missing the end date. Start dates are 2026-11-01 to 2026-11-30.",
        ),
        (
            "compare",
            "Compare either from 2026-11-01 to 2026-11-30 or 2026-12-01 to 2026-12-07.",
        ),
        (
            "compare",
            "Compare a period from 2026-11-01 to 2026-11-30; the next start might be "
            "2026-12-01 or 2026-12-07.",
        ),
        (
            "compare",
            "Here are 2026-11-01 to 2026-11-30. Also 2026-12-01 to 2026-12-07.",
        ),
        (
            "compare",
            "Compare 2026-11-01 to 2026-11-30 with 2026-12-01 to 2026-12-07, "
            "unless we should use last week.",
        ),
    ],
)
def test_ambiguous_or_incomplete_endpoints_never_read_ledger(ledger, operation, question):
    client, adapter, db = ledger
    adapter.route.return_value = json.dumps({"operation": operation, "topic": None})
    statements = []

    def capture_sql(connection, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(db.engine, "before_cursor_execute", capture_sql)
    try:
        response = ask(client, question)
    finally:
        event.remove(db.engine, "before_cursor_execute", capture_sql)

    assert response.status_code == 200, response.text
    assert statements == []
    assert response.json()["kind"] == "clarification"
    assert "preset" in response.json()["message"].lower()
    assert "periods" not in response.json()
    adapter.route.assert_called_once_with(question)


@pytest.mark.parametrize(
    "question",
    [
        "Show spending by category from 2026-11-01 to 2026-11-30",
        "Break down spending between 2026-11-01 and 2026-11-30.",
        "Show spending from 2026-11-01 through 2026-11-30, inclusive.",
        "Show spending with start date: 2026-11-01, end date: 2026-11-30.",
        "Show spending with start date: 2026-11-01. End date: 2026-11-30.",
        "Show spending from 2026-11-01 to 2026-11-30 (inclusive) by category.",
        "Can you show me my spending within the period from 2026-11-01 to 2026-11-30?",
        "How much did I spend on Fictional Supplies from 2026-11-01 to 2026-11-30?",
        "Break down my expenses and refunds during 2026-11-01 through 2026-11-30.",
    ],
)
def test_supported_explicit_single_ranges_include_both_dates(ledger, question):
    client, _, _ = ledger
    for day, cents in [
        ("2026-10-31", 1000),
        ("2026-11-01", 100),
        ("2026-11-30", 289),
        ("2026-12-01", 1000),
    ]:
        add(client, day, -cents, "expense")

    period = ask(client, question).json()["periods"][0]

    assert period["range"] == FIRST
    assert period["expenses_cents"] == "389"


@pytest.mark.parametrize(
    "question",
    [
        "Compare spending from 2026-12-01 to 2026-12-07 with 2026-11-01 to 2026-11-30",
        "Compare between 2026-12-01 and 2026-12-07 versus from 2026-11-01 through 2026-11-30.",
        "Compare start=2026-12-01, end=2026-12-07 with start=2026-11-01, end=2026-11-30.",
        "What changed between 2026-12-01 to 2026-12-07 and 2026-11-01 to 2026-11-30 in the ledger?",
    ],
)
def test_comparisons_preserve_requested_period_order_and_inclusive_bounds(ledger, question):
    client, adapter, _ = ledger
    adapter.route.return_value = '{"operation":"compare","topic":null}'
    for day, cents in [
        ("2026-10-31", 1000),
        ("2026-11-01", 100),
        ("2026-11-30", 289),
        ("2026-12-01", 43),
        ("2026-12-07", 39),
        ("2026-12-08", 1000),
    ]:
        add(client, day, -cents, "expense")

    body = ask(client, question).json()

    assert [period["range"] for period in body["periods"]] == [SECOND, FIRST]
    assert [period["expenses_cents"] for period in body["periods"]] == ["82", "389"]
    assert body["change"]["net_spending_cents"] == "307"
