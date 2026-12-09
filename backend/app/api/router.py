import hashlib
import json
import math
import sqlite3
from datetime import date, timedelta

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.backup import (
    BackupValidationError,
    RestoreConflict,
    read_backup,
    restore_backup,
    snapshot,
)
from app.categorization import categorize_with_rules, infer_kind, normalize_merchant
from app.database import Database
from app.export import build_transaction_csv
from app.imports import CsvMapping, ImportValidationError, parse_csv
from app.models import (
    CustomCategory,
    DuplicateReview,
    ImportBatch,
    MerchantRule,
    RecurringReview,
    Transaction,
)
from app.schemas import (
    CategoryCreate,
    CategoryRead,
    DuplicatePairMutation,
    MerchantRuleCreate,
    MerchantRuleRead,
    MerchantRuleUpdate,
    RecurringReset,
    RecurringReviewMutation,
    TransactionCreate,
    TransactionPage,
    TransactionRead,
    TransactionUpdate,
)
from app.services.duplicates import detect_duplicates
from app.services.recurring import detect_recurring, project_next_date

MAX_CSV_BYTES = 5 * 1024 * 1024
DEFAULT_CATEGORIES = [
    "Food and dining",
    "Groceries",
    "Housing",
    "Utilities",
    "Transportation",
    "Shopping",
    "Entertainment",
    "Healthcare",
    "Education",
    "Subscriptions",
    "Income",
    "Transfers",
    "Other",
]


def build_router(database: Database) -> APIRouter:
    router = APIRouter(prefix="/api")

    def session_dependency():
        with database.session_factory() as session:
            yield session

    async def read_csv(file: UploadFile) -> bytes:
        content = await file.read(MAX_CSV_BYTES + 1)
        if len(content) > MAX_CSV_BYTES:
            raise HTTPException(status_code=413, detail="CSV files must be 5 MiB or smaller")
        if not content:
            raise HTTPException(status_code=422, detail="CSV file is empty")
        return content

    def read_mapping(raw: str) -> CsvMapping:
        try:
            return CsvMapping(**json.loads(raw))
        except (TypeError, json.JSONDecodeError) as exc:
            raise HTTPException(status_code=422, detail="Mapping must be valid JSON") from exc

    def all_category_names(session: Session) -> list[str]:
        custom = session.scalars(select(CustomCategory.name)).all()
        legacy = session.scalars(select(Transaction.category).distinct()).all()
        return sorted(set(DEFAULT_CATEGORIES) | set(custom) | set(legacy), key=str.casefold)

    def category_lookup(session: Session) -> dict[str, str]:
        names = [
            *DEFAULT_CATEGORIES,
            *session.scalars(select(CustomCategory.name)).all(),
            *session.scalars(select(Transaction.category).distinct()).all(),
        ]
        lookup: dict[str, str] = {}
        for name in names:
            lookup.setdefault(name.casefold(), name)
        return lookup

    def merchant_rule_payload(rule: MerchantRule) -> MerchantRuleRead:
        return MerchantRuleRead(id=rule.id, merchant=rule.pattern, category=rule.category)

    def validate_rule(
        session: Session,
        merchant: str,
        category: str,
        excluding_id: int | None = None,
    ) -> tuple[str, str]:
        normalized = normalize_merchant(merchant)
        if not normalized:
            raise HTTPException(
                status_code=422,
                detail="Merchant must produce a non-empty normalized merchant key",
            )
        if len(normalized) > 200:
            raise HTTPException(
                status_code=422, detail="Normalized merchant keys are limited to 200 characters"
            )
        target = category_lookup(session).get(category.strip().casefold())
        if not target:
            raise HTTPException(status_code=422, detail=f"Unknown category: {category}")
        duplicate = session.scalar(select(MerchantRule).where(MerchantRule.pattern == normalized))
        if duplicate and duplicate.id != excluding_id:
            raise HTTPException(
                status_code=409,
                detail=f"A rule for normalized merchant {normalized} already exists",
            )
        return normalized, target

    def recurring_candidate(session: Session, merchant: str):
        normalized = normalize_merchant(merchant)
        candidates = detect_recurring(session.scalars(select(Transaction)).all())
        return next((item for item in candidates if item.merchant == normalized), None)

    def recurring_payload(candidate, review: RecurringReview | None):
        effective_amount = (
            review.override_amount_cents
            if review and review.override_amount_cents is not None
            else candidate.typical_amount_cents
        )
        effective_frequency = (
            review.override_frequency
            if review and review.override_frequency is not None
            else candidate.frequency
        )
        return {
            "merchant": candidate.merchant,
            "typical_amount_cents": effective_amount,
            "frequency": effective_frequency,
            "detected_amount_cents": candidate.typical_amount_cents,
            "detected_frequency": candidate.frequency,
            "amount_overridden": bool(
                review and review.override_amount_cents is not None
            ),
            "cadence_overridden": bool(
                review and review.override_frequency is not None
            ),
            "review_status": review.decision if review else "pending",
            "last_observed": candidate.last_observed,
            "next_expected": project_next_date(
                candidate.last_observed, effective_frequency
            ),
            "confidence": candidate.confidence,
            "occurrences": candidate.occurrences,
            "evidence": candidate.evidence,
        }

    def canonical_pair(transaction_ids: tuple[int, int]) -> tuple[int, int]:
        return tuple(sorted(transaction_ids))

    def transaction_fingerprint(transaction: Transaction) -> str:
        material = json.dumps(
            [
                transaction.description,
                transaction.date.isoformat(),
                transaction.merchant_normalized,
                transaction.amount_cents,
                transaction.account or "",
            ],
            separators=(",", ":"),
            ensure_ascii=False,
        )
        return hashlib.sha256(material.encode("utf-8")).hexdigest()

    def duplicate_candidate_map(transactions):
        return {
            canonical_pair(candidate.transaction_ids): candidate
            for candidate in detect_duplicates(transactions)
        }

    def duplicate_review_for_pair(
        session: Session, pair: tuple[int, int]
    ) -> DuplicateReview | None:
        return session.scalar(
            select(DuplicateReview).where(
                DuplicateReview.left_transaction_id == pair[0],
                DuplicateReview.right_transaction_id == pair[1],
            )
        )

    def load_duplicate_pair(
        session: Session, transaction_ids: tuple[int, int]
    ) -> tuple[tuple[int, int], Transaction, Transaction]:
        pair = canonical_pair(transaction_ids)
        left = session.get(Transaction, pair[0])
        right = session.get(Transaction, pair[1])
        if not left or not right:
            raise HTTPException(
                status_code=404,
                detail="One or both transactions are no longer available",
            )
        return pair, left, right

    def current_duplicate_candidate(
        session: Session, pair: tuple[int, int]
    ):
        candidate = duplicate_candidate_map(
            session.scalars(select(Transaction)).all()
        ).get(pair)
        if not candidate:
            raise HTTPException(
                status_code=409,
                detail="These records are no longer a current duplicate candidate",
            )
        return candidate

    def duplicate_payload(candidate, dismissed: bool):
        return {
            "transaction_ids": list(canonical_pair(candidate.transaction_ids)),
            "merchant": candidate.merchant,
            "amount_cents": candidate.amount_cents,
            "dates": list(candidate.dates),
            "confidence": candidate.confidence,
            "evidence": candidate.evidence,
            "dismissed": dismissed,
        }

    def transaction_comparison_record(transaction: Transaction):
        return {
            "id": transaction.id,
            "description": transaction.description,
            "date": transaction.date,
            "amount_cents": transaction.amount_cents,
            "account": transaction.account,
        }

    def invalidate_duplicate_reviews(session: Session, transaction_id: int) -> None:
        session.execute(
            delete(DuplicateReview).where(
                or_(
                    DuplicateReview.left_transaction_id == transaction_id,
                    DuplicateReview.right_transaction_id == transaction_id,
                )
            )
        )

    @router.get("/health")
    def health():
        return {"status": "ok", "storage": "local"}

    @router.post("/imports/preview")
    async def preview_import(
        file: UploadFile = File(...),
        mapping: str = Form(...),
        positive_is: str = Form("credit"),
    ):
        try:
            return parse_csv(await read_csv(file), read_mapping(mapping), positive_is)
        except ImportValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @router.post("/imports/commit", status_code=201)
    async def commit_import(
        response: Response,
        file: UploadFile = File(...),
        mapping: str = Form(...),
        positive_is: str = Form("credit"),
        idempotency_key: str = Form(..., min_length=8, max_length=128),
        session: Session = Depends(session_dependency),
    ):
        content = await read_csv(file)
        source_hash = hashlib.sha256(content).hexdigest()
        existing = session.scalar(
            select(ImportBatch).where(
                or_(
                    ImportBatch.idempotency_key == idempotency_key,
                    ImportBatch.source_hash == source_hash,
                )
            )
        )
        if existing:
            response.status_code = status.HTTP_200_OK
            return {"imported_count": existing.imported_count, "already_processed": True}
        try:
            preview = parse_csv(content, read_mapping(mapping), positive_is)
        except ImportValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if preview.errors:
            raise HTTPException(
                status_code=422,
                detail={
                    "message": "Correct invalid rows before importing",
                    "errors": preview.errors,
                },
            )
        if not preview.rows:
            raise HTTPException(status_code=422, detail="The CSV contains no importable rows")
        batch = ImportBatch(
            idempotency_key=idempotency_key,
            source_hash=source_hash,
            imported_count=len(preview.rows),
        )
        session.add(batch)
        session.flush()
        rules = {
            rule.pattern: rule.category
            for rule in session.scalars(select(MerchantRule)).all()
        }
        for row in preview.rows:
            category = categorize_with_rules(row.description, row.amount_cents, rules)
            kind = infer_kind(row.description, row.amount_cents)
            session.add(
                Transaction(
                    date=row.date,
                    description=row.description,
                    merchant_normalized=normalize_merchant(row.description),
                    amount_cents=row.amount_cents,
                    category=category,
                    kind=kind,
                    account=row.account,
                    import_batch_id=batch.id,
                    source_row=row.row_number,
                )
            )
        session.commit()
        return {"imported_count": len(preview.rows), "already_processed": False}

    @router.get("/transactions", response_model=TransactionPage)
    def list_transactions(
        search: str | None = None,
        category: str | None = None,
        needs_review: bool = False,
        start_date: date | None = None,
        end_date: date | None = None,
        sort: str = Query("date_desc", pattern="^(date_desc|date_asc|amount_desc|amount_asc)$"),
        page: int = Query(1, ge=1),
        page_size: int = Query(25, ge=1, le=100),
        session: Session = Depends(session_dependency),
    ):
        conditions = []
        if search:
            needle = f"%{search.strip()}%"
            conditions.append(
                or_(
                    Transaction.description.ilike(needle),
                    Transaction.merchant_normalized.ilike(needle),
                )
            )
        if category:
            conditions.append(Transaction.category == category)
        if needs_review:
            conditions.append(Transaction.needs_review)
        if start_date:
            conditions.append(Transaction.date >= start_date)
        if end_date:
            conditions.append(Transaction.date <= end_date)
        total = session.scalar(select(func.count(Transaction.id)).where(*conditions)) or 0
        order = {
            "date_desc": (Transaction.date.desc(), Transaction.id.desc()),
            "date_asc": (Transaction.date.asc(), Transaction.id.asc()),
            "amount_desc": (Transaction.amount_cents.desc(), Transaction.id.desc()),
            "amount_asc": (Transaction.amount_cents.asc(), Transaction.id.asc()),
        }[sort]
        items = session.scalars(
            select(Transaction)
            .where(*conditions)
            .order_by(*order)
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        return TransactionPage(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            pages=max(1, math.ceil(total / page_size)),
        )

    @router.get("/transactions/export")
    def export_transactions(session: Session = Depends(session_dependency)):
        transactions = session.scalars(
            select(Transaction).order_by(Transaction.date.asc(), Transaction.id.asc())
        ).all()
        filename = f"ledger-transactions-{date.today().isoformat()}.csv"
        return Response(
            content=build_transaction_csv(list(transactions)),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Cache-Control": "no-store",
            },
        )

    @router.post("/transactions", response_model=TransactionRead, status_code=201)
    def create_transaction(
        payload: TransactionCreate, session: Session = Depends(session_dependency)
    ):
        normalized_merchant = normalize_merchant(payload.description)
        rule = None
        if payload.category is None:
            rule = session.scalar(
                select(MerchantRule).where(MerchantRule.pattern == normalized_merchant)
            )
        category = payload.category or (
            rule.category
            if rule
            else categorize_with_rules(payload.description, payload.amount_cents, {})
        )
        kind = payload.kind or infer_kind(payload.description, payload.amount_cents)
        transaction = Transaction(
            **payload.model_dump(exclude={"category", "kind"}),
            category=category,
            kind=kind,
            kind_confirmed=payload.kind is not None and payload.kind != "needs_review",
            merchant_normalized=normalized_merchant,
        )
        session.add(transaction)
        session.commit()
        session.refresh(transaction)
        return transaction

    @router.patch("/transactions/{transaction_id}", response_model=TransactionRead)
    def update_transaction(
        transaction_id: int,
        payload: TransactionUpdate,
        session: Session = Depends(session_dependency),
    ):
        transaction = session.get(Transaction, transaction_id)
        if not transaction:
            raise HTTPException(status_code=404, detail="Transaction not found")
        changes = payload.model_dump(exclude_unset=True)
        if (
            changes.get("kind", transaction.kind) == "needs_review"
            and changes.get("amount_cents", transaction.amount_cents) <= 0
        ):
            raise HTTPException(
                status_code=422,
                detail=(
                    "Needs review applies only to positive credits. Choose a type for this amount."
                ),
            )
        # Omitting kind on an unrelated edit preserves both legacy and new unresolved credits.
        if payload.kind is not None:
            transaction.kind_confirmed = payload.kind != "needs_review"
        duplicate_fields = {"description", "date", "amount_cents", "account"}
        if any(
            key in duplicate_fields and getattr(transaction, key) != value
            for key, value in changes.items()
        ):
            invalidate_duplicate_reviews(session, transaction.id)
        for key, value in changes.items():
            setattr(transaction, key, value)
        if payload.description is not None:
            transaction.merchant_normalized = normalize_merchant(payload.description)
        session.commit()
        session.refresh(transaction)
        return transaction

    @router.delete("/transactions/{transaction_id}", status_code=204)
    def delete_transaction(transaction_id: int, session: Session = Depends(session_dependency)):
        transaction = session.get(Transaction, transaction_id)
        if not transaction:
            raise HTTPException(status_code=404, detail="Transaction not found")
        invalidate_duplicate_reviews(session, transaction.id)
        session.delete(transaction)
        session.commit()

    @router.get("/categories")
    def categories(session: Session = Depends(session_dependency)):
        return all_category_names(session)

    @router.post("/categories", response_model=CategoryRead, status_code=201)
    def create_category(
        payload: CategoryCreate, session: Session = Depends(session_dependency)
    ):
        normalized = payload.name.casefold()
        if normalized in category_lookup(session):
            raise HTTPException(
                status_code=409, detail=f"Category {payload.name} already exists"
            )
        category = CustomCategory(name=payload.name, normalized_name=normalized)
        session.add(category)
        session.commit()
        return CategoryRead(name=category.name)

    @router.get("/merchant-rules", response_model=list[MerchantRuleRead])
    def merchant_rules(session: Session = Depends(session_dependency)):
        rules = session.scalars(select(MerchantRule).order_by(MerchantRule.pattern)).all()
        return [merchant_rule_payload(rule) for rule in rules]

    @router.post("/merchant-rules", response_model=MerchantRuleRead, status_code=201)
    def create_merchant_rule(
        payload: MerchantRuleCreate, session: Session = Depends(session_dependency)
    ):
        merchant, category = validate_rule(
            session, payload.merchant, payload.category
        )
        rule = MerchantRule(pattern=merchant, category=category)
        session.add(rule)
        session.commit()
        session.refresh(rule)
        return merchant_rule_payload(rule)

    @router.patch("/merchant-rules/{rule_id}", response_model=MerchantRuleRead)
    def update_merchant_rule(
        rule_id: int,
        payload: MerchantRuleUpdate,
        session: Session = Depends(session_dependency),
    ):
        rule = session.get(MerchantRule, rule_id)
        if not rule:
            raise HTTPException(status_code=404, detail="Merchant rule not found")
        merchant, category = validate_rule(
            session,
            payload.merchant if payload.merchant is not None else rule.pattern,
            payload.category if payload.category is not None else rule.category,
            excluding_id=rule.id,
        )
        rule.pattern = merchant
        rule.category = category
        session.commit()
        session.refresh(rule)
        return merchant_rule_payload(rule)

    @router.delete("/merchant-rules/{rule_id}", status_code=204)
    def delete_merchant_rule(
        rule_id: int, session: Session = Depends(session_dependency)
    ):
        rule = session.get(MerchantRule, rule_id)
        if not rule:
            raise HTTPException(status_code=404, detail="Merchant rule not found")
        session.delete(rule)
        session.commit()

    @router.get("/dashboard")
    def dashboard(
        start_date: date | None = None,
        end_date: date | None = None,
        session: Session = Depends(session_dependency),
    ):
        conditions = []
        if start_date:
            conditions.append(Transaction.date >= start_date)
        if end_date:
            conditions.append(Transaction.date <= end_date)
        transactions = session.scalars(
            select(Transaction).where(*conditions).order_by(Transaction.date, Transaction.id)
        ).all()
        income = sum(
            item.amount_cents
            for item in transactions
            if item.kind == "income" and item.amount_cents > 0
        )
        expenses = -sum(
            item.amount_cents
            for item in transactions
            if item.kind == "expense" and item.amount_cents < 0
        )
        refunds = sum(
            item.amount_cents
            for item in transactions
            if item.kind == "refund" and item.amount_cents > 0
        )
        expense_total = max(0, expenses - refunds)
        category_totals = {}
        monthly = {}
        for item in transactions:
            if item.kind in {"expense", "refund"} and not item.needs_review:
                signed_spend = -item.amount_cents
                category_totals[item.category] = (
                    category_totals.get(item.category, 0) + signed_spend
                )
                month = item.date.strftime("%Y-%m")
                monthly[month] = monthly.get(month, 0) + signed_spend
        expenses_only = [
            item for item in transactions if item.kind == "expense" and item.amount_cents < 0
        ]
        return {
            "income_cents": income,
            "unresolved_credit_count": sum(item.needs_review for item in transactions),
            "unresolved_credit_cents": sum(
                item.amount_cents for item in transactions if item.needs_review
            ),
            "expense_cents": expense_total,
            "net_cash_flow_cents": income - expense_total,
            "spending_by_category": [
                {"category": key, "amount_cents": max(0, value)}
                for key, value in sorted(
                    category_totals.items(), key=lambda item: item[1], reverse=True
                )
                if value > 0
            ],
            "monthly_spending": [
                {"month": key, "amount_cents": max(0, value)}
                for key, value in sorted(monthly.items())
            ],
            "recent_transactions": [
                TransactionRead.model_validate(item) for item in reversed(transactions[-6:])
            ],
            "largest_expenses": [
                TransactionRead.model_validate(item) for item in sorted(
                    expenses_only, key=lambda item: (item.amount_cents, item.id)
                )[:5]
            ],
        }

    @router.get("/insights/recurring")
    def recurring(
        include_dismissed: bool = False,
        session: Session = Depends(session_dependency),
    ):
        reviews = {
            review.merchant: review
            for review in session.scalars(select(RecurringReview)).all()
        }
        results = []
        for candidate in detect_recurring(session.scalars(select(Transaction)).all()):
            review = reviews.get(candidate.merchant)
            if review and review.decision == "dismissed" and not include_dismissed:
                continue
            results.append(recurring_payload(candidate, review))
        return results

    @router.post("/insights/recurring/review")
    def review_recurring(
        payload: RecurringReviewMutation,
        session: Session = Depends(session_dependency),
    ):
        candidate = recurring_candidate(session, payload.merchant)
        if not candidate:
            raise HTTPException(
                status_code=409,
                detail="This pattern is no longer a current recurring candidate",
            )
        review = session.scalar(
            select(RecurringReview).where(
                RecurringReview.merchant == candidate.merchant
            )
        )
        if not review:
            review = RecurringReview(
                merchant=candidate.merchant, decision=payload.decision
            )
            session.add(review)
        review.decision = payload.decision
        review.override_amount_cents = (
            payload.expected_amount_cents if payload.decision == "reviewed" else None
        )
        review.override_frequency = (
            payload.cadence if payload.decision == "reviewed" else None
        )
        session.commit()
        session.refresh(review)
        return recurring_payload(candidate, review)

    @router.post("/insights/recurring/reset")
    def reset_recurring(
        payload: RecurringReset,
        session: Session = Depends(session_dependency),
    ):
        candidate = recurring_candidate(session, payload.merchant)
        if not candidate:
            raise HTTPException(
                status_code=409,
                detail="This pattern is no longer a current recurring candidate",
            )
        review = session.scalar(
            select(RecurringReview).where(
                RecurringReview.merchant == candidate.merchant
            )
        )
        if review:
            session.delete(review)
            session.commit()
        return recurring_payload(candidate, None)

    @router.get("/insights/duplicates")
    def duplicates(
        include_dismissed: bool = False,
        session: Session = Depends(session_dependency),
    ):
        transactions = session.scalars(select(Transaction)).all()
        reviews = {
            (review.left_transaction_id, review.right_transaction_id): review
            for review in session.scalars(select(DuplicateReview)).all()
        }
        results = []
        changed = False
        transaction_by_id = {item.id: item for item in transactions}
        for pair, candidate in duplicate_candidate_map(transactions).items():
            review = reviews.get(pair)
            if review:
                left = transaction_by_id[pair[0]]
                right = transaction_by_id[pair[1]]
                valid = (
                    review.left_fingerprint == transaction_fingerprint(left)
                    and review.right_fingerprint == transaction_fingerprint(right)
                )
                if not valid:
                    session.delete(review)
                    review = None
                    changed = True
            dismissed = review is not None
            if dismissed and not include_dismissed:
                continue
            results.append(duplicate_payload(candidate, dismissed))
        if changed:
            session.commit()
        return results

    @router.get("/insights/duplicates/compare")
    def compare_duplicate(
        left_id: int,
        right_id: int,
        session: Session = Depends(session_dependency),
    ):
        pair, left, right = load_duplicate_pair(session, (left_id, right_id))
        candidate = current_duplicate_candidate(session, pair)
        review = duplicate_review_for_pair(session, pair)
        dismissed = bool(
            review
            and review.left_fingerprint == transaction_fingerprint(left)
            and review.right_fingerprint == transaction_fingerprint(right)
        )
        return {
            **duplicate_payload(candidate, dismissed),
            "records": [
                transaction_comparison_record(left),
                transaction_comparison_record(right),
            ],
        }

    @router.post("/insights/duplicates/dismiss")
    def dismiss_duplicate(
        payload: DuplicatePairMutation,
        session: Session = Depends(session_dependency),
    ):
        pair, left, right = load_duplicate_pair(session, payload.transaction_ids)
        candidate = current_duplicate_candidate(session, pair)
        review = duplicate_review_for_pair(session, pair)
        if not review:
            review = DuplicateReview(
                left_transaction_id=pair[0],
                right_transaction_id=pair[1],
                left_fingerprint="",
                right_fingerprint="",
            )
            session.add(review)
        review.left_fingerprint = transaction_fingerprint(left)
        review.right_fingerprint = transaction_fingerprint(right)
        session.commit()
        return duplicate_payload(candidate, True)

    @router.post("/insights/duplicates/restore")
    def restore_duplicate(
        payload: DuplicatePairMutation,
        session: Session = Depends(session_dependency),
    ):
        pair, _left, _right = load_duplicate_pair(session, payload.transaction_ids)
        candidate = current_duplicate_candidate(session, pair)
        review = duplicate_review_for_pair(session, pair)
        if review:
            session.delete(review)
            session.commit()
        return duplicate_payload(candidate, False)

    @router.post("/demo", status_code=201)
    def load_demo(session: Session = Depends(session_dependency)):
        if session.scalar(select(func.count(Transaction.id))):
            raise HTTPException(
                status_code=409, detail="Demo data can only be loaded into an empty ledger"
            )
        today = date(2026, 11, 23)
        demo = [
            (today - timedelta(days=90), "UCSD PAYROLL", 148500, "Income", "income"),
            (today - timedelta(days=60), "UCSD PAYROLL", 151200, "Income", "income"),
            (today - timedelta(days=30), "UCSD PAYROLL", 149800, "Income", "income"),
            (date(2026, 9, 5), "NETFLIX.COM", -1599, "Subscriptions", "expense"),
            (date(2026, 10, 5), "NETFLIX.COM", -1599, "Subscriptions", "expense"),
            (date(2026, 11, 4), "NETFLIX.COM", -1599, "Subscriptions", "expense"),
            (today - timedelta(days=2), "TRADER JOE'S #123", -6842, "Groceries", "expense"),
            (today - timedelta(days=5), "BLUE BOTTLE COFFEE", -675, "Food and dining", "expense"),
            (today - timedelta(days=8), "UCSD BOOKSTORE", -4299, "Education", "expense"),
            (today - timedelta(days=10), "SDGE UTILITIES", -7840, "Utilities", "expense"),
            (today - timedelta(days=1), "CAMPUS MARKET", -1275, "Groceries", "expense"),
            (today - timedelta(days=1), "CAMPUS MARKET", -1275, "Groceries", "expense"),
            (today, "GROCERY REFUND", 1050, "Groceries", "refund"),
        ]
        for transaction_date, description, cents, category, kind in demo:
            session.add(
                Transaction(
                    date=transaction_date,
                    description=description,
                    merchant_normalized=normalize_merchant(description),
                    amount_cents=cents,
                    category=category,
                    kind=kind,
                    account="Demo checking",
                )
            )
        session.commit()
        return {"created": len(demo), "fictional": True}

    @router.get("/settings/backup")
    def download_backup(session: Session = Depends(session_dependency)):
        backup = snapshot(session)
        filename = f"ledger-backup-{date.today().isoformat()}.json"
        return Response(
            content=backup.model_dump_json(indent=2),
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Cache-Control": "no-store",
            },
        )

    def validate_backup_file(content: bytes):
        try:
            return read_backup(content, DEFAULT_CATEGORIES)
        except BackupValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @router.post("/settings/restore/preview")
    def preview_backup(response: Response, file: UploadFile = File(...)):
        content = file.file.read()
        backup = validate_backup_file(content)
        response.headers["Cache-Control"] = "no-store"
        return {
            "version": backup.version,
            "counts": backup.counts(),
            "sha256": hashlib.sha256(content).hexdigest(),
        }

    @router.post("/settings/restore", status_code=204)
    def commit_backup_restore(
        file: UploadFile = File(...),
        sha256: str = Form(...),
        session: Session = Depends(session_dependency),
    ):
        content = file.file.read()
        if hashlib.sha256(content).hexdigest() != sha256:
            raise HTTPException(
                status_code=409, detail="The backup changed. Choose and review the file again."
            )
        backup = validate_backup_file(content)
        try:
            restore_backup(session, backup)
        except RestoreConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except SQLAlchemyError as exc:
            code = getattr(getattr(exc, "orig", None), "sqlite_errorcode", 0)
            if code & 0xFF in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                raise HTTPException(
                    status_code=409,
                    detail="The Ledger database is busy. Wait for other changes and try again.",
                ) from exc
            raise HTTPException(
                status_code=500,
                detail="The backup could not be saved. Check local storage and retry the restore.",
            ) from exc

    @router.delete("/settings/data", status_code=204)
    def delete_all_data(session: Session = Depends(session_dependency)):
        session.execute(delete(DuplicateReview))
        session.execute(delete(RecurringReview))
        session.execute(delete(MerchantRule))
        session.execute(delete(Transaction))
        session.execute(delete(ImportBatch))
        session.execute(delete(CustomCategory))
        session.commit()

    return router
