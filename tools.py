import json
from db import get_conn

with open("knowledge_base.json", "r", encoding="utf-8") as f:
    KB_DATA = json.load(f)

def get_service_status(service_key: str) -> dict:
    """Read-only tool to check live status of vpn, email, or software_access."""
    conn = get_conn()
    row = conn.execute("SELECT * FROM service_statuses WHERE service_key = ?", (service_key,)).fetchone()
    conn.close()
    if not row:
        return {"service_key": service_key, "status": "unknown", "message": "Service not found."}
    return dict(row)

def search_runbooks(query: str, category: str = None) -> list:
    """Read-only keyword search across internal policies and Ubuntu/Thunderbird docs."""
    query_words = set(query.lower().split())
    scored = []
    for rb in KB_DATA["runbooks"]:
        if category and rb["category"] != category:
            continue
        text = f"{rb['title']} {rb['content']}".lower()
        overlap = sum(1 for w in query_words if len(w) > 2 and w in text)
        if overlap > 0 or rb["category"] == category:
            scored.append((overlap, rb))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [item[1] for item in scored[:3]]

def find_related_tickets(category: str, exclude_id: str = None) -> list:
    """Read-only tool to find recent tickets in the same service category."""
    conn = get_conn()
    rows = conn.execute(
        "SELECT id, subject, status FROM tickets WHERE expected_category = ? AND id != ? LIMIT 3",
        (category, exclude_id or "")
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]
