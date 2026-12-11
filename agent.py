import os
import json
from pydantic import BaseModel
from tools import get_service_status, search_runbooks, find_related_tickets

class TicketExtraction(BaseModel):
    category: str           # "vpn", "email", or "software_access"
    symptoms: str
    platform: str
    error_text: str
    business_impact: str
    is_vague: bool
    missing_info: list[str]

def extract_ticket_details(subject: str, body: str) -> TicketExtraction:
    text = f"{subject} {body}".lower()
    
    # Optional LLM extraction if API key is configured (supports OpenAI or local Ollama via base_url)
    api_key = os.getenv("OPENAI_API_KEY")
    if api_key:
        try:
            from openai import OpenAI
            client = OpenAI(api_key=api_key, base_url=os.getenv("OPENAI_BASE_URL"))
            prompt = (
                "Extract IT ticket fields into JSON with keys: category (must be 'vpn', 'email', or 'software_access'), "
                "symptoms, platform, error_text, business_impact, is_vague (boolean), missing_info (list of strings). "
                f"Subject: {subject}\nBody: {body}"
            )
            resp = client.chat.completions.create(
                model=os.getenv("LLM_MODEL", "gpt-4o-mini"),
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                temperature=0
            )
            data = json.loads(resp.choices[0].message.content)
            return TicketExtraction(**data)
        except Exception:
            pass  # Fallback to deterministic extractor below

    # Deterministic fallback extractor
    if "vpn" in text or "globalprotect" in text:
        cat = "vpn"
    elif "email" in text or "thunderbird" in text or "imap" in text or "mailbox" in text:
        cat = "email"
    else:
        cat = "software_access"

    platform = "Ubuntu Linux" if "ubuntu" in text or "linux" in text else ("Windows/Mac" if "laptop" in text else "Unknown")
    error_text = "Gateway Unreachable" if "gateway unreachable" in text else ("None provided")
    impact = "High (Client demo)" if "demo" in text or "urgent" in text else "Normal"
    
    missing = []
    if cat == "vpn" and len(body.split()) < 12 and platform == "Unknown":
        missing.extend(["Operating System (Windows/macOS/Ubuntu)", "Exact error message shown in GlobalProtect"])
    elif cat == "software_access" and not any(tool in text for tool in ["tableau", "aws", "vs code", "slack", "adobe", "zoom"]):
        missing.extend(["Exact software application name", "Business justification and manager name"])

    return TicketExtraction(
        category=cat,
        symptoms=subject,
        platform=platform,
        error_text=error_text,
        business_impact=impact,
        is_vague=len(missing) > 0,
        missing_info=missing
    )

def triage_ticket(ticket: dict) -> dict:
    # 1. Extract structured fields
    extracted = extract_ticket_details(ticket["subject"], ticket["body"])
    cat = extracted.category

    # 2. Call read-only tools
    status_info = get_service_status(cat)
    runbooks = search_runbooks(f"{ticket['subject']} {ticket['body']}", category=cat)
    related = find_related_tickets(cat, exclude_id=ticket["id"])

    tool_results = {
        "service_status": status_info,
        "runbooks_found": [rb["id"] for rb in runbooks],
        "related_tickets": related
    }

    # 3. Deterministic Python Routing Rules
    # Rule A: Active outage overrides normal troubleshooting or clarification
    if status_info.get("status") == "outage":
        action = "escalate_incident"
        queue = "Major-Incident-Queue"
        citations = [f"ServiceStatus:{status_info.get('incident_id', 'ACTIVE-OUTAGE')}"]
        draft = (
            f"Hi,\n\nWe are currently experiencing a known service outage affecting {status_info['service_name']} "
            f"({status_info.get('incident_id')}: {status_info['message']}).\n\n"
            f"Please do not reinstall your client. We have linked your ticket to the active incident queue and will notify you once service is restored."
        )

    # Rule B: Restricted software or shared mailbox policy requires human approval/provisioning
    elif cat == "software_access" and any(k in ticket["body"].lower() for k in ["tableau", "aws", "adobe", "jetbrains"]):
        action = "escalate_handoff"
        queue = "IAM-Provisioning"
        citations = [rb["id"] for rb in runbooks]
        draft = (
            f"HANDOFF SUMMARY FOR IAM-PROVISIONING:\n"
            f"- Requester: {ticket['requester']}\n"
            f"- Request: {ticket['subject']}\n"
            f"- Policy Applied: {runbooks[0]['id']} ({runbooks[0]['title']})\n"
            f"- Action Needed: Verify manager approval and provision licensed software access."
        )

    # Rule C: Ticket is missing critical diagnostic details -> ask targeted clarification
    elif extracted.is_vague:
        action = "ask_clarification"
        queue = "Tier-1-Clarification"
        citations = [rb["id"] for rb in runbooks]
        questions = "\n".join([f"- {q}" for q in extracted.missing_info])
        draft = (
            f"Hi,\n\nTo help resolve your {cat.replace('_', ' ')} request quickly, could you please share:\n"
            f"{questions}\n\nOnce you reply with these details, we can provide the exact steps or route your request."
        )

    # Rule D: Clear issue with approved runbook -> draft grounded response
    else:
        action = "draft_reply"
        queue = "Tier-1-AutoDraft"
        citations = [rb["id"] for rb in runbooks]
        steps = "\n\n".join([f"[{rb['id']} - {rb['source']}]: {rb['content']}" for rb in runbooks])
        draft = (
            f"Hi,\n\nBased on our troubleshooting documentation, please try the following steps:\n\n"
            f"{steps}\n\nLet us know if the issue persists after completing these steps."
        )

    return {
        "category": cat,
        "extracted": extracted.model_dump(),
        "tool_results": tool_results,
        "citations": citations,
        "action": action,
        "queue": queue,
        "draft": draft
    }
