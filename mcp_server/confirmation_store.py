import uuid

from db.database import save_pending_confirmation


def create_confirmation(farmer_id: str, records: list[dict], text: str) -> str:
    confirm_id = str(uuid.uuid4())
    save_pending_confirmation(confirm_id, farmer_id, records, text)
    return confirm_id
