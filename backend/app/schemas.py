from datetime import date as Date
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

TransactionKind = Literal["expense", "income", "transfer", "refund"]


class TransactionCreate(BaseModel):
    date: Date
    description: str = Field(min_length=1, max_length=500)
    amount_cents: int
    category: str | None = Field(default=None, min_length=1, max_length=80)
    kind: TransactionKind | None = None
    account: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)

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
