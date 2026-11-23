import re
from collections.abc import Mapping

CATEGORY_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Subscriptions", ("NETFLIX", "SPOTIFY", "HULU", "APPLE.COM/BILL", "ADOBE")),
    ("Groceries", ("TRADER JOE", "WHOLE FOODS", "SAFEWAY", "RALPHS", "MARKET")),
    ("Food and dining", ("CAFE", "COFFEE", "RESTAURANT", "DOORDASH", "CHIPOTLE")),
    ("Transportation", ("UBER", "LYFT", "SHELL", "CHEVRON", "TRANSIT", "PARKING")),
    ("Housing", ("RENT", "PROPERTY MANAGEMENT")),
    ("Utilities", ("SDGE", "ELECTRIC", "WATER", "INTERNET", "MOBILE")),
    ("Shopping", ("AMAZON", "TARGET", "BOOKSTORE")),
    ("Entertainment", ("CINEMA", "STEAM", "TICKETMASTER")),
    ("Healthcare", ("PHARMACY", "CVS", "DENTAL", "MEDICAL")),
    ("Education", ("UCSD", "TUITION", "COURSE")),
)


def categorize(description: str, amount_cents: int) -> str:
    normalized = description.upper()
    if amount_cents > 0 and any(word in normalized for word in ("PAYROLL", "SALARY", "DEPOSIT")):
        return "Income"
    for category, needles in CATEGORY_RULES:
        if any(needle in normalized for needle in needles):
            return category
    return "Other"


def infer_kind(description: str, amount_cents: int) -> str:
    return "income" if categorize(description, amount_cents) == "Income" else "expense"


def categorize_with_rules(
    description: str, amount_cents: int, rules: Mapping[str, str]
) -> str:
    return rules.get(normalize_merchant(description), categorize(description, amount_cents))


def normalize_merchant(description: str) -> str:
    text = description.upper().strip()
    text = re.sub(r"^(SQ|TST|PAYPAL|POS|DEBIT)\s*[*-]?\s*", "", text)
    text = re.sub(r"\s+#?\d{3,}\b", "", text)
    text = re.sub(r"\s+\b(CA|NY|TX|ONLINE)\b$", "", text)
    text = re.sub(r"[^A-Z0-9&' ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()
