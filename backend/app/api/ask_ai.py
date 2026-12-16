from fastapi import APIRouter, Response

from app.ask_ai import (
    AskAdapter,
    InvalidModelOutput,
    Preset,
    Question,
    RuntimeUnavailable,
    parse_model_output,
    plan_question,
    run_preset,
)
from app.budget import BaselineMonth, BudgetDraft, calculate_draft, read_baseline
from app.database import Database


def build_ask_router(database: Database, adapter: AskAdapter) -> APIRouter:
    router = APIRouter(prefix="/api/ask-ai")

    @router.post("/question")
    def ask(payload: Question, response: Response):
        response.headers["Cache-Control"] = "no-store"
        try:
            route = parse_model_output(adapter.route(payload.question))
        except RuntimeUnavailable:
            return {
                "kind": "unavailable",
                "reason": "runtime",
                "message": "The local AI model is unavailable. Use the preset controls below.",
            }
        except InvalidModelOutput:
            return {
                "kind": "unavailable",
                "reason": "invalid_output",
                "message": "The local AI returned an invalid route. Use the preset controls below.",
            }
        plan = plan_question(route, payload.question)
        if isinstance(plan, dict):
            return plan
        with database.session_factory() as session:
            return run_preset(session, plan)

    @router.post("/preset")
    def preset(payload: Preset, response: Response):
        response.headers["Cache-Control"] = "no-store"
        with database.session_factory() as session:
            return run_preset(session, payload)

    @router.post("/budget/baseline")
    def budget_baseline(payload: BaselineMonth, response: Response):
        response.headers["Cache-Control"] = "no-store"
        with database.session_factory() as session:
            return read_baseline(session, payload)

    @router.post("/budget/calculate")
    def budget_calculate(payload: BudgetDraft, response: Response):
        response.headers["Cache-Control"] = "no-store"
        return calculate_draft(payload)

    return router
