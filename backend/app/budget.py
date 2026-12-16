from calendar import monthrange
from datetime import date
from typing import Annotated

from pydantic import Field, StringConstraints, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ask_ai import DateRange, StrictModel, summarize, wire_cents
from app.models import Transaction

# Use digit strings at the JSON boundary so JS clients retain every cent.
Cents = Annotated[str, StringConstraints(strict=True, pattern=r"^[0-9]{1,30}$")]
Category = Annotated[str, StringConstraints(strict=True, strip_whitespace=True,
                                           min_length=1, max_length=80)]


class BaselineMonth(StrictModel):
    month: str = Field(pattern=r"^[0-9]{4}-(?:0[1-9]|1[0-2])$")

    def date_range(self) -> DateRange:
        start = date.fromisoformat(f"{self.month}-01")
        return DateRange(
            start_date=start,
            end_date=start.replace(day=monthrange(start.year, start.month)[1]),
        )

    @model_validator(mode="after")
    def completed_month(self):
        if self.date_range().end_date >= date.today():
            raise ValueError("Choose a completed calendar month.")
        return self


class CategoryLimit(StrictModel):
    category: Category
    limit_cents: Cents


class SavingsScenario(StrictModel):
    category: Category
    move_cents: Cents


class BudgetDraft(StrictModel):
    income_cents: Cents
    target_savings_cents: Cents
    limits: list[CategoryLimit]
    scenario: SavingsScenario | None = None

    @model_validator(mode="after")
    def valid_limits_and_scenario(self):
        limits = {row.category.casefold(): int(row.limit_cents) for row in self.limits}
        if len(limits) != len(self.limits):
            raise ValueError("Each category can have one spending limit.")
        if self.scenario:
            available = limits.get(self.scenario.category.casefold(), 0)
            if not 0 < int(self.scenario.move_cents) <= available:
                raise ValueError("Enter a positive amount within the selected category's limit.")
        return self


def read_baseline(session: Session, month: BaselineMonth) -> dict:
    period = month.date_range()
    rows = session.execute(select(
        Transaction.date,
        Transaction.kind,
        Transaction.amount_cents,
        Transaction.category,
        Transaction.needs_review,
        Transaction.kind_confirmed,
    ).where(Transaction.date.between(period.start_date, period.end_date)))
    unconfirmed_cents = unconfirmed_count = 0
    activity = []
    for day, kind, amount, category, needs_review, confirmed in rows:
        if kind == "expense" and amount < 0 and not confirmed:
            unconfirmed_cents -= amount
            unconfirmed_count += 1
        else:
            activity.append((day, kind, amount, category, needs_review))
    spending = summarize(activity, period)
    return wire_cents({
        **spending,
        "categories": [wire_cents(row) for row in spending["categories"]],
        "unconfirmed_expenses_cents": unconfirmed_cents,
        "unconfirmed_expense_count": unconfirmed_count,
    })


def calculate_draft(draft: BudgetDraft) -> dict:
    income = int(draft.income_cents)
    savings = int(draft.target_savings_cents)
    limits = {row.category: int(row.limit_cents) for row in draft.limits}

    def totals(limits: dict[str, int], savings: int) -> dict:
        spending = sum(limits.values())
        allocated = spending + savings
        return wire_cents({
            "income_cents": income,
            "spending_cents": spending,
            "savings_cents": savings,
            "allocated_cents": allocated,
            "remaining_cents": income - allocated,
            "limits": [
                wire_cents({"category": category, "limit_cents": cents})
                for category, cents in limits.items()
            ],
        })

    base = totals(limits, savings)
    scenario = None
    if draft.scenario:
        selected = draft.scenario.category.casefold()
        category = next(key for key in limits if key.casefold() == selected)
        amount = int(draft.scenario.move_cents)
        limits[category] -= amount
        scenario = totals(limits, savings + amount)
    return {"base": base, "scenario": scenario}
