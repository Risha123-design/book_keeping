from mcp_server.app import mcp
from mcp_server.confirmation_store import create_confirmation


def format_money(amount: float | int | None) -> str:
    if amount is None:
        return "0 LKR"
    value = float(amount)
    if value.is_integer():
        return f"{int(value):,} LKR"
    return f"{value:,.2f} LKR"


def format_label(value: str | None) -> str:
    if not value:
        return "Other"
    return value.replace("_", " ").title()


@mcp.tool()
async def generate_confirmation(farmer_id: str, records: list[dict], text: str) -> dict:
    """
    Generate farmer confirmation message.
    """
    confirm_id = create_confirmation(farmer_id, records, text)

    lines = []
    for index, record in enumerate(records, start=1):
        details = [f"{format_label(record['category'])} {record['type']}"]
        if record.get("quantity") is not None and record.get("unit"):
            details.append(f"quantity {record['quantity']} {record['unit']}")
        if record.get("price_per_unit") is not None:
            price_unit = record.get("price_unit") or "unit"
            details.append(f"price {format_money(record['price_per_unit'])} per {price_unit}")
        details.append(f"total {format_money(record['amount'])}")
        lines.append(f"{index}. {', '.join(details)}")

    message = (
        f"I understood:\n"
        f"{chr(10).join(lines)}\n\n"
        f"Reply YES to save\n"
        f"Reply NO to cancel"
    )

    return {
        "confirm_id": confirm_id,
        "message": message
    }
