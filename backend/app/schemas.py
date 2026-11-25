from datetime import date as Date
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

TransactionKind = Literal["expense", "income", "transfer", "refund", "needs_review"]


class TransactionCreate(BaseModel):
    date: Date
    description: str = Field(min_length=1, max_length=500)
    amount_cents: int
    category: str | None = Field(default=None, min_length=1, max_length=80)
    kind: TransactionKind | None = None
    account: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def review_requires_positive_credit(self):
        if self.kind == "needs_review" and self.amount_cents <= 0:
            raise ValueError("Needs review applies only to positive credits; choose a type")
        return self

    @field_validator("amount_cents")
    @classmethod
    def amount_must_not_be_zero(cls, value: int) -> int:
        if value == 0:
            raise ValueError("Amount cannot be zero")
        return value


class TransactionUpdate(BaseModel):
    date: Date | None = None
    description: str | None = Field(default=None, min_length=1, max_length=500)
    amount_cents: int | None = None
    category: str | None = Field(default=None, min_length=1, max_length=80)
    kind: TransactionKind | None = None
    account: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("amount_cents")
    @classmethod
    def amount_must_not_be_zero(cls, value: int | None) -> int | None:
        if value == 0:
            raise ValueError("Amount cannot be zero")
        return value


class TransactionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    date: Date
    description: str
    merchant_normalized: str
    amount_cents: int
    category: str
    kind: str
    needs_review: bool
    account: str | None
    notes: str | None
    created_at: datetime


class TransactionPage(BaseModel):
    items: list[TransactionRead]
    total: int
    page: int
    page_size: int
    pages: int


class CategoryCreate(BaseModel):
    name: str = Field(max_length=80)

    @field_validator("name")
    @classmethod
    def name_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Category name cannot be blank")
        return value


class CategoryRead(BaseModel):
    name: str


class MerchantRuleCreate(BaseModel):
    merchant: str = Field(min_length=1, max_length=500)
    category: str = Field(min_length=1, max_length=80)


class MerchantRuleUpdate(BaseModel):
    merchant: str | None = Field(default=None, min_length=1, max_length=500)
    category: str | None = Field(default=None, min_length=1, max_length=80)

    @model_validator(mode="after")
    def at_least_one_field(self):
        if self.merchant is None and self.category is None:
            raise ValueError("Provide a merchant or category to update")
        return self


class MerchantRuleRead(BaseModel):
    id: int
    merchant: str
    category: str


ReviewDecision = Literal["recurring", "reviewed", "dismissed"]
ReviewFrequency = Literal["weekly", "monthly", "quarterly", "annual"]


class RecurringReviewMutation(BaseModel):
    merchant: str = Field(min_length=1, max_length=250)
    decision: ReviewDecision
    expected_amount_cents: int | None = None
    cadence: ReviewFrequency | None = None

    @model_validator(mode="after")
    def validate_override_shape(self):
        has_override = self.expected_amount_cents is not None or self.cadence is not None
        if self.decision == "reviewed" and not has_override:
            raise ValueError("Saving a reviewed pattern requires an amount or cadence override")
        if self.decision != "reviewed" and has_override:
            raise ValueError("Overrides can only be saved with a reviewed decision")
        if self.expected_amount_cents is not None and self.expected_amount_cents >= 0:
            raise ValueError("Expected recurring charge amount must be negative cents")
        return self


class RecurringReset(BaseModel):
    merchant: str = Field(min_length=1, max_length=250)


class DuplicatePairMutation(BaseModel):
    transaction_ids: tuple[int, int]

    @field_validator("transaction_ids")
    @classmethod
    def pair_must_contain_two_distinct_ids(cls, value: tuple[int, int]):
        if value[0] == value[1]:
            raise ValueError("Duplicate comparison requires two different transactions")
        return value
