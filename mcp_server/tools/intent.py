import re

from mcp_server.app import mcp


TYPE_KEYWORDS = {
    "expense": ["spent", "expense", "paid", "bought", "cost"],
    "income": ["earned", "income", "received", "sold", "sale", "revenue"],
    "yield": ["harvested", "yield", "picked", "collected", "kg", "kilo", "quintal"],
    "stock": ["stock", "inventory", "remaining", "available", "left"],
}

CATEGORY_KEYWORDS = {
    "fertilizer": ["fertilizer", "urea", "compost", "manure"],
    "seed": ["seed", "seeds", "nursery"],
    "labor": ["labor", "labour", "worker", "wages", "salary"],
    "transport": ["transport", "delivery", "vehicle", "fuel", "diesel", "petrol"],
    "energy": ["electricity", "power", "current", "energy", "pump"],
    "pesticide": ["pesticide", "spray", "chemical", "fungicide", "herbicide"],
    "irrigation": ["irrigation", "water", "watering", "drip"],
    "sale": ["sale", "sold", "market", "buyer", "trader"],
    "harvest": ["harvest", "yield", "picked", "collected"],
    "stock": ["stock", "inventory", "available", "remaining"],
}

QUANTITY_UNIT_PATTERN = re.compile(
    r"(?P<quantity>\d+(?:,\d{3})*(?:\.\d+)?)\s*(?P<unit>kg|kgs|kilograms|kilo|l|liters|litres|bags|bag|crates|crate|units?)\b"
)
PRICE_PATTERN = re.compile(
    r"(?:at|for|x|per)\s*(?P<price>\d+(?:,\d{3})*(?:\.\d+)?)\s*(?:lkr|rs\.?|rupees?)?(?:\s*(?:per|/)\s*(?P<price_unit>kg|kilo|unit|bag|crate|liter|litre))?"
)
AMOUNT_PATTERN = re.compile(r"(?P<amount>\d+(?:,\d{3})*(?:\.\d+)?)")
SEGMENT_SPLIT_PATTERN = re.compile(r"\s+(?:and|,|&)\s+")


def _parse_number(value: str | None) -> float | None:
    if not value:
        return None
    return float(value.replace(",", ""))


def _detect_type(text_lower: str) -> str:
    scores = {
        record_type: sum(1 for keyword in keywords if keyword in text_lower)
        for record_type, keywords in TYPE_KEYWORDS.items()
    }
    best_type = max(scores, key=scores.get)
    return best_type if scores[best_type] > 0 else "expense"


def _detect_category(text_lower: str, record_type: str) -> str:
    for category, keywords in CATEGORY_KEYWORDS.items():
        if any(keyword in text_lower for keyword in keywords):
            return category

    if record_type == "income":
        return "sale"
    if record_type == "yield":
        return "harvest"
    if record_type == "stock":
        return "stock"
    return "other"


def _build_record(segment: str, overall_type: str, full_text: str) -> dict | None:
    segment_lower = segment.lower().strip()
    if not segment_lower:
        return None

    record_type = _detect_type(segment_lower)
    if record_type == "expense" and overall_type != "expense":
        if not any(keyword in segment_lower for keyword in TYPE_KEYWORDS["expense"]):
            record_type = overall_type
    elif record_type != overall_type and not any(
        keyword in segment_lower for keyword in TYPE_KEYWORDS.get(record_type, [])
    ):
        record_type = overall_type

    category = _detect_category(segment_lower, record_type)

    amount_match = AMOUNT_PATTERN.search(segment_lower)
    if not amount_match:
        return None
    amount = _parse_number(amount_match.group("amount")) or 0.0

    quantity_match = QUANTITY_UNIT_PATTERN.search(segment_lower)
    quantity = _parse_number(quantity_match.group("quantity")) if quantity_match else None
    unit = quantity_match.group("unit") if quantity_match else None

    price_match = PRICE_PATTERN.search(segment_lower)
    price_per_unit = _parse_number(price_match.group("price")) if price_match else None
    price_unit = price_match.group("price_unit") if price_match else None

    if record_type in {"yield", "stock"} and quantity is not None:
        amount = quantity
    elif record_type == "income" and quantity is not None and price_per_unit is not None:
        amount = quantity * price_per_unit

    return {
        "type": record_type,
        "category": category,
        "amount": amount,
        "quantity": quantity,
        "unit": unit,
        "price_per_unit": price_per_unit,
        "price_unit": price_unit,
        "text": full_text,
    }


@mcp.tool()
async def extract_intent(text: str) -> dict:
    """
    Extract bookkeeping intent from text.
    """
    text_lower = text.lower()

    record_type = _detect_type(text_lower)
    category = _detect_category(text_lower, record_type)

    amount_match = AMOUNT_PATTERN.search(text_lower)
    amount = _parse_number(amount_match.group("amount")) if amount_match else 0.0

    quantity_match = QUANTITY_UNIT_PATTERN.search(text_lower)
    quantity = _parse_number(quantity_match.group("quantity")) if quantity_match else None
    unit = quantity_match.group("unit") if quantity_match else None

    price_match = PRICE_PATTERN.search(text_lower)
    price_per_unit = _parse_number(price_match.group("price")) if price_match else None
    price_unit = price_match.group("price_unit") if price_match else None

    if record_type in {"yield", "stock"} and quantity is not None:
        amount = quantity
    elif record_type == "income" and quantity is not None and price_per_unit is not None:
        amount = quantity * price_per_unit

    segments = [segment.strip() for segment in SEGMENT_SPLIT_PATTERN.split(text) if segment.strip()]
    records = []
    for segment in segments:
        record = _build_record(segment, record_type, text)
        if record is not None:
            records.append(record)

    if not records:
        records = [{
            "type": record_type,
            "category": category,
            "amount": amount,
            "quantity": quantity,
            "unit": unit,
            "price_per_unit": price_per_unit,
            "price_unit": price_unit,
            "text": text,
        }]

    return {
        "type": record_type,
        "category": category,
        "amount": amount,
        "quantity": quantity,
        "unit": unit,
        "price_per_unit": price_per_unit,
        "price_unit": price_unit,
        "records": records,
    }
