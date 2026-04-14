from fastapi import FastAPI, Request, Response
from requests.auth import HTTPBasicAuth
from twilio.rest import Client
from twilio.twiml.messaging_response import MessagingResponse

import re
import requests
from pydub import AudioSegment
import os
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID")

from agent.graph import build_graph
from db.database import (
    delete_pending_confirmation,
    delete_zero_amount_other_records,
    get_category_totals_for_range,
    get_latest_pending_confirmation,
    get_recent_records,
    get_totals_for_range,
    get_weekly_category_totals,
    get_weekly_totals,
    init_db,
    save_record,
)

app = FastAPI()
init_db()
graph = build_graph()

# Twilio credentials for local testing.

# AUTH_TOKEN = "19b751c2d91c064b788dc2c74df4298c"
# TWILIO_WHATSAPP_NUMBER = "whatsapp:+14133316933"

client = Client(ACCOUNT_SID, AUTH_TOKEN)


def twilio_message_response(message: str) -> Response:
    twilio_response = MessagingResponse()
    twilio_response.message(message)
    twiml = str(twilio_response)
    print("TWIML RESPONSE:", twiml)
    return Response(content=twiml, media_type="application/xml")


def normalize_reply(body: str) -> str:
    return body.strip().upper()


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


def format_record_line(index: int, record: dict) -> str:
    parts = [f"{index}. {format_label(record['category'])} {record['type']} - {format_money(record['amount'])}"]
    if record.get("quantity") is not None and record.get("unit"):
        parts.append(f"{record['quantity']} {record['unit']}")
    if record.get("price_per_unit") is not None:
        price_unit = record.get("price_unit") or "unit"
        parts.append(f"{format_money(record['price_per_unit'])}/{price_unit}")
    return ", ".join(parts)


def is_smalltalk_message(body: str) -> bool:
    normalized_text = re.sub(r"[^a-z0-9\s]", " ", body.lower())
    normalized_text = re.sub(r"\s+", " ", normalized_text).strip()
    return normalized_text in {
        "ok",
        "okay",
        "hi",
        "hello",
        "thanks",
        "thank you",
        "good",
        "great",
    }


def detect_range_key(normalized_text: str) -> tuple[str, str]:
    if "yesterday" in normalized_text:
        return "yesterday", "yesterday"
    if "today" in normalized_text:
        return "today", "today"
    if "last month" in normalized_text:
        return "last_month", "last month"
    if "this month" in normalized_text:
        return "this_month", "this month"
    if "last week" in normalized_text:
        return "last_week", "last week"
    if "this week" in normalized_text:
        return "this_week", "this week"
    if "weekly" in normalized_text:
        return "this_week", "this week"
    if "summary" in normalized_text:
        return "last_7_days", "last 7 days"
    return "last_7_days", "last 7 days"


def handle_summary_request(from_number: str, body: str) -> str | None:
    text = body.lower()
    normalized_text = re.sub(r"[^a-z0-9\s]", " ", text)
    normalized_text = re.sub(r"\s+", " ", normalized_text).strip()
    range_key, range_label = detect_range_key(normalized_text)
    metric_text = normalized_text
    for phrase in [
        "today",
        "yesterday",
        "this week",
        "last week",
        "weekly",
        "this month",
        "last month",
        "summary",
    ]:
        metric_text = metric_text.replace(phrase, " ")
    metric_text = re.sub(r"\s+", " ", metric_text).strip()

    category_aliases = {
        "fertilizer": ["fertilizer", "fertiliser"],
        "seed": ["seed", "seeds"],
        "labor": ["labor", "labour", "wages"],
        "transport": ["transport", "fuel", "diesel", "petrol"],
        "energy": ["energy", "electricity", "power"],
        "pesticide": ["pesticide", "spray", "chemical"],
        "irrigation": ["irrigation", "water"],
        "sale": ["sale", "sales", "income"],
    }

    for category, aliases in category_aliases.items():
        if any(alias in normalized_text for alias in aliases) and any(
            phrase in normalized_text for phrase in ["today", "yesterday", "this week", "last week", "weekly", "this month", "last month", "total", "summary"]
        ):
            totals = get_category_totals_for_range(
                from_number,
                range_key,
                "income" if category == "sale" else "expense",
                limit=20,
            )
            category_total = next((item for item in totals if item["category"] == category), None)
            if category_total is None:
                return f"No {category} records found for {range_label}."
            return (
                f"Your {format_label(category)} total for {range_label}:\n"
                f"Amount: {format_money(category_total['total_amount'])}\n"
                f"Records: {category_total['count']}"
            )

    if any(phrase in normalized_text for phrase in ["show my records", "my records", "show records", "recent records"]):
        records = get_recent_records(from_number)
        if not records:
            return "No saved records found yet."
        lines = ["Your recent records:"]
        lines.extend(format_record_line(index, record) for index, record in enumerate(records, start=1))
        return "\n".join(lines)

    if metric_text in {"net", "net total"}:
        totals = get_totals_for_range(from_number, range_key)
        if totals["record_count"] == 0:
            return f"No records found for {range_label}."
        return f"Your net total for {range_label}: {format_money(totals['net_total'])}"

    if metric_text in {"top expense categories", "expense categories"}:
        expense_categories = get_category_totals_for_range(from_number, range_key, "expense")
        if not expense_categories:
            return f"No expense categories found for {range_label}."
        lines = [f"Top expense categories for {range_label}:"]
        lines.extend(
            f"{index}. {format_label(item['category'])} - {format_money(item['total_amount'])} ({item['count']} records)"
            for index, item in enumerate(expense_categories, start=1)
        )
        return "\n".join(lines)

    if metric_text in {"top income categories", "income categories"}:
        income_categories = get_category_totals_for_range(from_number, range_key, "income", limit=5)
        if not income_categories:
            return f"No income categories found for {range_label}."
        lines = [f"Top income categories for {range_label}:"]
        lines.extend(
            f"{index}. {format_label(item['category'])} - {format_money(item['total_amount'])} ({item['count']} records)"
            for index, item in enumerate(income_categories, start=1)
        )
        return "\n".join(lines)

    if metric_text in {"total expense", "expense total"}:
        totals = get_totals_for_range(from_number, range_key)
        if totals["record_count"] == 0:
            return f"No records found for {range_label}."
        return f"Your total expense for {range_label}: {format_money(totals['expense_total'])}"

    if metric_text in {"total income", "income total"}:
        totals = get_totals_for_range(from_number, range_key)
        if totals["record_count"] == 0:
            return f"No records found for {range_label}."
        return f"Your total income for {range_label}: {format_money(totals['income_total'])}"

    if normalized_text in {"clean junk records", "clean test records"}:
        deleted_count = delete_zero_amount_other_records(from_number)
        return f"Cleanup complete. Removed {deleted_count} junk records."

    if any(phrase in normalized_text for phrase in ["today", "yesterday", "this week", "last week", "weekly summary", "this month", "last month", "summary"]):
        totals = get_totals_for_range(from_number, range_key)
        if totals["record_count"] == 0:
            return f"No records found for {range_label}."
        expense_categories = get_category_totals_for_range(from_number, range_key, "expense")
        income_categories = get_category_totals_for_range(from_number, range_key, "income", limit=3)

        lines = [
            f"Your summary for {range_label}:",
            f"Expense: {format_money(totals['expense_total'])}",
            f"Income: {format_money(totals['income_total'])}",
            f"Yield/stock amount: {totals['yield_total']}",
            f"Net: {format_money(totals['net_total'])}",
            f"Records: {totals['record_count']}",
        ]

        if expense_categories:
            lines.append("")
            lines.append("Top expense categories:")
            lines.extend(
                f"{index}. {format_label(item['category'])} - {format_money(item['total_amount'])} ({item['count']} records)"
                for index, item in enumerate(expense_categories, start=1)
            )

        if income_categories:
            lines.append("")
            lines.append("Top income categories:")
            lines.extend(
                f"{index}. {format_label(item['category'])} - {format_money(item['total_amount'])} ({item['count']} records)"
                for index, item in enumerate(income_categories, start=1)
            )

        return "\n".join(lines)

    return None


def handle_confirmation_reply(from_number: str, reply: str) -> str:
    pending = get_latest_pending_confirmation(from_number)

    if pending is None:
        return "There is no pending record to confirm."

    if reply == "YES":
        for record in pending["records"]:
            save_record(from_number, record)
        delete_pending_confirmation(pending["confirm_id"])
        saved_count = len(pending["records"])
        if saved_count == 1:
            record = pending["record"]
            return (
                "Saved successfully.\n"
                f"{format_label(record['category'])} {record['type']} of {format_money(record['amount'])} recorded."
            )
        return (
            "Saved successfully.\n"
            f"{saved_count} records were recorded."
        )

    delete_pending_confirmation(pending["confirm_id"])
    return "Cancelled. The record was not saved."


@app.post("/whatsapp")
async def whatsapp_webhook(request: Request):
    form = await request.form()
    data = dict(form)

    print("\nFULL FORM:", data)

    from_number = data.get("From")
    body = data.get("Body", "").strip()
    num_media = int(data.get("NumMedia", 0))

    if num_media == 0 and body:
        normalized_reply = normalize_reply(body)

        if normalized_reply in {"YES", "NO"}:
            return twilio_message_response(
                handle_confirmation_reply(from_number, normalized_reply)
            )

        if is_smalltalk_message(body):
            return twilio_message_response(
                "I can help you save bookkeeping records or show summaries. Try 'show my records' or 'weekly summary'."
            )

        summary_response = handle_summary_request(from_number, body)
        if summary_response is not None:
            return twilio_message_response(summary_response)

        result = await graph.ainvoke({
            "farmer_id": from_number,
            "transcript": body,
        })

        print("GRAPH RESULT:", result)
        return twilio_message_response(result["confirmation"]["message"])

    if num_media > 0:
        media_url = data.get("MediaUrl0")

        audio_data = requests.get(
            media_url,
            auth=HTTPBasicAuth(ACCOUNT_SID, AUTH_TOKEN),
        ).content

        with open("voice.ogg", "wb") as file_obj:
            file_obj.write(audio_data)

        audio = AudioSegment.from_file("voice.ogg", format="ogg")
        audio = audio.set_channels(1).set_frame_rate(16000)
        audio.export("voice.wav", format="wav")

        result = await graph.ainvoke({
            "farmer_id": from_number,
            "audio_path": "voice.wav",
        })

        print("GRAPH RESULT:", result)
        return twilio_message_response(result["confirmation"]["message"])

    return Response(content="", media_type="application/xml")
