from db import init_db, get_conn, set_service_status
from agent import triage_ticket

def run_evaluation():
    init_db()
    conn = get_conn()
    tickets = [dict(r) for r in conn.execute("SELECT * FROM tickets").fetchall()]
    conn.close()

    print("=== DEMO: 'VPN won't connect' (TKT-101) ===")
    vpn_ticket = next(t for t in tickets if t["id"] == "TKT-101")

    # Run 1: Normal status
    set_service_status("vpn", "operational", None, "All VPN gateways operating normally.")
    res_normal = triage_ticket(vpn_ticket)
    print(f"[Run 1 - Normal Status]  Action: {res_normal['action']} | Queue: {res_normal['queue']}")

    # Run 2: Outage status (exact same ticket wording)
    set_service_status("vpn", "outage", "INC-9042", "Primary VPN gateway authentication timing out globally.")
    res_outage = triage_ticket(vpn_ticket)
    print(f"[Run 2 - Outage Status]  Action: {res_outage['action']} | Queue: {res_outage['queue']}\n")

    # Reset to normal for full dataset check
    set_service_status("vpn", "operational", None, "All VPN gateways operating normally.")

    cat_correct = 0
    route_correct = 0
    for t in tickets:
        out = triage_ticket(t)
        if out["category"] == t["expected_category"]:
            cat_correct += 1
        if out["action"] == t["expected_route_normal"]:
            route_correct += 1

    total = len(tickets)
    print(f"=== BENCHMARK METRICS ({total} tickets) ===")
    print(f"Category Accuracy: {cat_correct}/{total} ({cat_correct/total:.0%})")
    print(f"Routing Accuracy:  {route_correct}/{total} ({route_correct/total:.0%})")

if __name__ == "__main__":
    run_evaluation()
