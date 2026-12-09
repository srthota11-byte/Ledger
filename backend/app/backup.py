"""Version 1 of Ledger's local, lossless SQLite backup."""

import json
from collections import Counter
from datetime import date
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    NaiveDatetime,
    ValidationError,
    model_validator,
)
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import (
    CustomCategory,
    DuplicateReview,
    ImportBatch,
    MerchantRule,
    RecurringReview,
    Transaction,
)
from app.schemas import ReviewDecision, ReviewFrequency, TransactionKind

FORMAT = "ledger-backup"
VERSION = 1
MIN_SQLITE_INT = -(2**63)
MAX_SQLITE_INT = 2**63 - 1
Identifier = Annotated[int, Field(gt=0, le=MAX_SQLITE_INT)]
Cents = Annotated[int, Field(ge=MIN_SQLITE_INT, le=MAX_SQLITE_INT)]
Hash = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
CategoryName = Annotated[str, Field(min_length=1, max_length=80)]


class BackupValidationError(ValueError):
    pass


class RestoreConflict(Exception):
    pass


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: Identifier


class ImportRecord(Record):
    idempotency_key: Annotated[str, Field(min_length=8, max_length=128)]
    source_hash: Hash
    imported_count: Identifier
    created_at: NaiveDatetime


class TransactionRecord(Record):
    date: date
    description: Annotated[str, Field(min_length=1)]
    merchant_normalized: str
    amount_cents: Cents
    category: CategoryName
    kind: TransactionKind
    kind_confirmed: bool
    account: str | None
    notes: str | None
    import_batch_id: Identifier | None
    source_row: Annotated[int, Field(ge=2, le=MAX_SQLITE_INT)] | None
    created_at: NaiveDatetime
    updated_at: NaiveDatetime

    @model_validator(mode="after")
    def check_amount_and_source(self):
        if self.amount_cents == 0:
            raise ValueError("amount must be nonzero signed cents")
        if self.kind == "needs_review" and (self.amount_cents <= 0 or self.kind_confirmed):
            raise ValueError("Needs review requires an unconfirmed positive credit")
        if (self.import_batch_id is None) != (self.source_row is None):
            raise ValueError("import batch and source row must be supplied together")
        return self


class CategoryRecord(Record):
    name: CategoryName
    normalized_name: str
    created_at: NaiveDatetime

    @model_validator(mode="after")
    def check_name(self):
        if not self.name.strip() or self.name.strip() != self.name:
            raise ValueError("category name must be nonblank and trimmed")
        if self.normalized_name != self.name.casefold():
            raise ValueError("normalized category name must match the category")
        return self


class MerchantRuleRecord(Record):
    pattern: Annotated[str, Field(min_length=1, max_length=200)]
    category: CategoryName


class RecurringReviewRecord(Record):
    merchant: str
    decision: ReviewDecision
    override_amount_cents: Annotated[Cents, Field(lt=0)] | None
    override_frequency: ReviewFrequency | None
    created_at: NaiveDatetime
    updated_at: NaiveDatetime

    @model_validator(mode="after")
    def check_overrides(self):
        has_override = self.override_amount_cents is not None or self.override_frequency is not None
        if (self.decision == "reviewed") != has_override:
            raise ValueError(
                "provide an override only for a reviewed decision"
            )
        return self


class DuplicateReviewRecord(Record):
    left_transaction_id: Identifier
    right_transaction_id: Identifier
    left_fingerprint: Hash
    right_fingerprint: Hash
    created_at: NaiveDatetime
    updated_at: NaiveDatetime

    @model_validator(mode="after")
    def check_pair(self):
        if self.left_transaction_id >= self.right_transaction_id:
            raise ValueError("duplicate review must reference an ordered pair of distinct IDs")
        return self


class BackupV1(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    format: Literal["ledger-backup"]
    version: Literal[1]
    custom_categories: list[CategoryRecord]
    import_batches: list[ImportRecord]
    transactions: list[TransactionRecord]
    merchant_rules: list[MerchantRuleRecord]
    recurring_reviews: list[RecurringReviewRecord]
    duplicate_reviews: list[DuplicateReviewRecord]

    def counts(self):
        return {table.name: len(getattr(self, table.name)) for table in TABLES}


# Order matters: imported transactions follow their batches, and pairs follow transactions.
RECORD_TYPES = {
    CustomCategory.__table__: CategoryRecord,
    ImportBatch.__table__: ImportRecord,
    Transaction.__table__: TransactionRecord,
    MerchantRule.__table__: MerchantRuleRecord,
    RecurringReview.__table__: RecurringReviewRecord,
    DuplicateReview.__table__: DuplicateReviewRecord,
}
TABLES = tuple(RECORD_TYPES)


def unique(values, description: str):
    seen = set()
    for value in values:
        if value in seen:
            raise BackupValidationError(f"The backup contains repeated {description}.")
        seen.add(value)
    return seen


def validate_references(backup: BackupV1, default_categories: list[str]) -> None:
    for table in TABLES:
        unique((row.id for row in getattr(backup, table.name)), f"IDs in {table.name}")
    unique((b.idempotency_key for b in backup.import_batches), "import retry keys")
    unique((b.source_hash for b in backup.import_batches), "import file hashes")
    unique(
        (
            *(name.casefold() for name in default_categories),
            *(row.normalized_name for row in backup.custom_categories),
        ),
        "category names",
    )
    # Rule targets and recurring merchants are literal keys. They can outlive transactions.
    unique((row.pattern for row in backup.merchant_rules), "merchant rule keys")
    unique((row.merchant for row in backup.recurring_reviews), "recurring review merchants")

    batch_counts = {row.id: row.imported_count for row in backup.import_batches}
    imported = [row for row in backup.transactions if row.import_batch_id is not None]
    unique(((row.import_batch_id, row.source_row) for row in imported), "source rows in a batch")
    for batch, count in Counter(row.import_batch_id for row in imported).items():
        if batch not in batch_counts:
            raise BackupValidationError("A backup transaction references a missing import batch.")
        if count > batch_counts[batch]:
            raise BackupValidationError(
                "A backup import batch has more rows than its import count."
            )

    transaction_ids = {row.id for row in backup.transactions}
    pairs = unique(
        ((row.left_transaction_id, row.right_transaction_id) for row in backup.duplicate_reviews),
        "duplicate review pairs",
    )
    if any(left not in transaction_ids or right not in transaction_ids for left, right in pairs):
        raise BackupValidationError("A backup duplicate review references a missing transaction.")


def json_object(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("Duplicate JSON fields")
    return result


def read_backup(content: bytes, default_categories: list[str]) -> BackupV1:
    try:
        source = content.decode("utf-8-sig")
        envelope = json.loads(source, object_pairs_hook=json_object)
    except (ValueError, RecursionError) as exc:
        raise BackupValidationError("Choose a valid UTF-8 Ledger backup JSON file.") from exc
    if not isinstance(envelope, dict) or envelope.get("format") != FORMAT:
        raise BackupValidationError("Choose a JSON file from Settings > Download backup.")
    if type(envelope.get("version")) is not int:
        raise BackupValidationError("This Ledger backup needs an integer format version.")
    if envelope["version"] != VERSION:
        raise BackupValidationError(
            "This backup version is unsupported. Use a Ledger version that supports the file."
        )
    del envelope
    try:
        backup = BackupV1.model_validate_json(source)
    except ValidationError as exc:
        first = exc.errors(include_input=False, include_url=False, include_context=False)[0]
        if first["type"] == "extra_forbidden":
            raise BackupValidationError("The backup contains unexpected fields.") from exc
        field = ".".join(str(part) for part in first["loc"])
        location = f" ({field})" if field else ""
        raise BackupValidationError(f"Invalid backup record{location}. {first['msg']}.") from exc
    validate_references(backup, default_categories)
    return backup


def snapshot(session: Session) -> BackupV1:
    with session.begin():
        # SQLite's legacy driver mode does not start a transaction for SELECT.
        session.execute(text("BEGIN"))
        rows = {}
        for table, record_type in RECORD_TYPES.items():
            columns = [table.c[name] for name in record_type.model_fields]
            rows[table.name] = [
                dict(row)
                for row in session.execute(select(*columns).order_by(table.c.id)).mappings()
            ]
    return BackupV1(format=FORMAT, version=VERSION, **rows)


def restore_backup(session: Session, backup: BackupV1) -> None:
    with session.begin():
        # Reserve the writer lock before checking emptiness. No writes can slip between them.
        session.execute(text("BEGIN IMMEDIATE"))
        for table in TABLES:
            if session.scalar(select(table.c.id).limit(1)) is not None:
                raise RestoreConflict(
                    "Restore requires an empty Ledger database. Open an empty Ledger and try again."
                )
        for table in TABLES:
            rows = getattr(backup, table.name)
            if rows:
                session.execute(table.insert(), [row.model_dump() for row in rows])
