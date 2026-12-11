import streamlit as st
from db import init_db, get_conn, set_service_status, save_triage_run, approve_triage_run
from agent import triage_ticket

st.set_page_config(page_title="IT Service Desk Triage Agent", layout="wide")
init_db()

st.title("IT Service Desk Triage Agent")

# Sidebar: Service Status Controls (for Outage Demo)
with st.sidebar:
    st.header("Service Status Controls")
    st.caption("Simulate a live outage to test routing rule changes.")
    vpn_outage = st.toggle("Simulate VPN Outage (INC-9042)", value=False)
    if vpn_outage:
        set_service_status("vpn", "outage", "INC-9042", "Primary VPN gateway authentication timing out globally.")
    else:
        set_service_status("vpn", "operational", None, "All VPN gateways operating normally.")

    st.divider()
    st.header("Ticket Inbox")
    conn = get_conn()
    tickets = [dict(r) for r in conn.execute("SELECT * FROM tickets").fetchall()]
    conn.close()

    ticket_labels = {t["id"]: f"{t['id']} | {t['subject']} ({t['status']})" for t in tickets}
    selected_id = st.radio("Select a ticket:", options=list(ticket_labels.keys()), format_func=lambda x: ticket_labels[x])

selected_ticket = next(t for t in tickets if t["id"] == selected_id)

# Main Layout: Left = Ticket & Triage Card, Right = Evidence & Editable Draft
col1, col2 = st.columns([1, 1.2])

with col1:
    st.subheader("Ticket Details")
    st.info(f"**From:** {selected_ticket['requester']}\n\n**Subject:** {selected_ticket['subject']}\n\n{selected_ticket['body']}")

    if st.button("Run Triage Agent", type="primary"):
        result = triage_ticket(selected_ticket)
        run_id = save_triage_run(selected_ticket["id"], result)
        st.session_state["current_result"] = result
        st.session_state["current_run_id"] = run_id

    if "current_result" in st.session_state:
        res = st.session_state["current_result"]
        st.subheader("Triage Card")
        st.metric("Recommended Queue", res["queue"], delta=res["action"])
        st.json(res["extracted"])

with col2:
    if "current_result" in st.session_state:
        res = st.session_state["current_result"]
        st.subheader("Tool Results & Citations")
        st.write("**Citations:**", ", ".join(res["citations"]))
        with st.expander("View Raw Tool Outputs", expanded=True):
            st.json(res["tool_results"])

        st.subheader("Editable Draft Response")
        edited_draft = st.text_area("Review or edit before approving:", value=res["draft"], height=220)

        if st.button("Approve Case"):
            approve_triage_run(st.session_state["current_run_id"], selected_ticket["id"], edited_draft)
            st.success(f"Case {selected_ticket['id']} approved and saved locally. (No external email sent).")
            st.rerun()
