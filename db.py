import sqlite3
import json
from datetime import datetime

DB_PATH = "triage_agent.db"

def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_conn()
    cur = conn.cursor()
    
    cur.execute("""
    CREATE TABLE IF NOT EXISTS tickets (
        id TEXT PRIMARY KEY,
        requester TEXT,
        subject TEXT,
        body TEXT,
        status TEXT DEFAULT 'open',
        expected_category TEXT,
        expected_route_normal TEXT,
        expected_route_outage TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS service_statuses (
        service_key TEXT PRIMARY KEY,
        service_name TEXT,
        status TEXT,
        incident_id TEXT,
        message TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS triage_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ticket_id TEXT,
        timestamp TEXT,
        category TEXT,
        extracted_json TEXT,
        tool_results_json TEXT,
        citations_json TEXT,
        recommended_action TEXT,
        recommended_queue TEXT,
        draft_response TEXT,
        reviewer_final_response TEXT,
        approved INTEGER DEFAULT 0
    )
    """)
    conn.commit()

    # Seed data if empty
    cur.execute("SELECT COUNT(*) FROM tickets")
    if cur.fetchone()[0] == 0:
        with open("knowledge_base.json", "r", encoding="utf-8") as f:
            kb = json.load(f)
        for t in kb["seed_tickets"]:
            cur.execute("""
                INSERT INTO tickets (id, requester, subject, body, expected_category, expected_route_normal, expected_route_outage)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (t["id"], t["requester"], t["subject"], t["body"], t["expected_category"], t["expected_route_normal"], t["expected_route_outage"]))
        
        for key, val in kb["service_statuses"].items():
            cur.execute("""
                INSERT INTO service_statuses (service_key, service_name, status, incident_id, message)
                VALUES (?, ?, ?, ?, ?)
            """, (key, val["service"], val["status"], val["incident_id"], val["message"]))
        conn.commit()
    conn.close()

def set_service_status(service_key: str, status: str, incident_id: str = None, message: str = ""):
    conn = get_conn()
    conn.execute("""
        UPDATE service_statuses
        SET status = ?, incident_id = ?, message = ?
        WHERE service_key = ?
    """, (status, incident_id, message, service_key))
    conn.commit()
    conn.close()

def save_triage_run(ticket_id: str, result: dict) -> int:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO triage_runs (
            ticket_id, timestamp, category, extracted_json, tool_results_json,
            citations_json, recommended_action, recommended_queue, draft_response, reviewer_final_response
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        ticket_id,
        datetime.utcnow().isoformat(),
        result["category"],
        json.dumps(result["extracted"]),
        json.dumps(result["tool_results"]),
        json.dumps(result["citations"]),
        result["action"],
        result["queue"],
        result["draft"],
        result["draft"]
    ))
    run_id = cur.lastrowid
    conn.commit()
    conn.close()
    return run_id

def approve_triage_run(run_id: int, ticket_id: str, edited_draft: str):
    conn = get_conn()
    conn.execute("""
        UPDATE triage_runs
        SET reviewer_final_response = ?, approved = 1
        WHERE id = ?
    """, (edited_draft, run_id))
    conn.execute("UPDATE tickets SET status = 'approved' WHERE id = ?", (ticket_id,))
    conn.commit()
    conn.close()
