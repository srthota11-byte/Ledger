from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    and_,
    false,
    func,
    or_,
)
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class ImportBatch(Base):
    __tablename__ = "import_batches"

    id: Mapped[int] = mapped_column(primary_key=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    source_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    imported_count: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    transactions: Mapped[list["Transaction"]] = relationship(back_populates="import_batch")


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (UniqueConstraint("import_batch_id", "source_row", name="uq_import_row"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    description: Mapped[str] = mapped_column(String(500))
    merchant_normalized: Mapped[str] = mapped_column(String(250), index=True)
    amount_cents: Mapped[int] = mapped_column(Integer)
    category: Mapped[str] = mapped_column(String(80), index=True, default="Other")
    kind: Mapped[str] = mapped_column(String(20), index=True, default="expense")
    kind_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    account: Mapped[str | None] = mapped_column(String(120), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    import_batch_id: Mapped[int | None] = mapped_column(
        ForeignKey("import_batches.id"), nullable=True
    )
    source_row: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )
    import_batch: Mapped[ImportBatch | None] = relationship(back_populates="transactions")

    @hybrid_property
    def needs_review(self) -> bool:
        return self.amount_cents > 0 and (
            self.kind == "needs_review" or (self.kind == "expense" and not self.kind_confirmed)
        )

    @needs_review.inplace.expression
    @classmethod
    def _needs_review_expression(cls):
        return and_(cls.amount_cents > 0, or_(
            cls.kind == "needs_review", and_(cls.kind == "expense", cls.kind_confirmed.is_(False))
        ))


class MerchantRule(Base):
    __tablename__ = "merchant_rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    pattern: Mapped[str] = mapped_column(String(200), unique=True)
    category: Mapped[str] = mapped_column(String(80))


class CustomCategory(Base):
    __tablename__ = "custom_categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    normalized_name: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class RecurringReview(Base):
    __tablename__ = "recurring_reviews"

    id: Mapped[int] = mapped_column(primary_key=True)
    merchant: Mapped[str] = mapped_column(String(250), unique=True, index=True)
    decision: Mapped[str] = mapped_column(String(20))
    override_amount_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)
    override_frequency: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )


class DuplicateReview(Base):
    __tablename__ = "duplicate_reviews"
    __table_args__ = (
        UniqueConstraint(
            "left_transaction_id", "right_transaction_id", name="uq_duplicate_review_pair"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    left_transaction_id: Mapped[int] = mapped_column(Integer, index=True)
    right_transaction_id: Mapped[int] = mapped_column(Integer, index=True)
    left_fingerprint: Mapped[str] = mapped_column(String(64))
    right_fingerprint: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )
