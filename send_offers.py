"""Part 5: draft offers, ask for approval in VierAugen and send only what a person approved.

    export VIERAUGEN_URL=http://localhost:8000 VIERAUGEN_KEY=your-automation-key
    python send_offers.py ask 3      # drafts 3 offers and puts them on the review desk
    python send_offers.py send       # "sends" the approved ones: they are written to artifacts/outbox.csv
"""
import csv
import json
import os
import sys

import pandas as pd

from retention.agent import Approval, draft, make_facts
from retention.data import ROOT
from retention.decision import Offer, choose, expected_profit

WAITING, OUTBOX = ROOT / "artifacts" / "waiting.json", ROOT / "artifacts" / "outbox.csv"


def best_customers(n):
    df = pd.read_csv(ROOT / "artifacts" / "customers.csv", keep_default_na=False)
    df = df.assign(profit=expected_profit(df["risk"], df["MonthlyCharges"]))
    return df[choose(df["risk"], df["MonthlyCharges"], budget=n * Offer().credit)].sort_values("profit", ascending=False)


def deliver(offer):
    """A real company would call its email system here."""
    new = not OUTBOX.exists()
    with open(OUTBOX, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["customer_id", "credit", "message"])
        if new:
            writer.writeheader()
        writer.writerow(offer)


def main(command, n=3):
    desk = Approval(os.environ["VIERAUGEN_URL"], os.environ["VIERAUGEN_KEY"])
    waiting = json.loads(WAITING.read_text()) if WAITING.exists() else {}
    if command == "ask":
        for c in best_customers(n).itertuples():
            facts = make_facts([r for r in c.reasons.split(";") if r], Offer().credit)
            text = draft(facts)
            action = desk.ask(c.customerID, facts["credit"], text["message"])
            waiting.setdefault(action, {"customer_id": c.customerID, "credit": facts["credit"], "message": text["message"]})
            print(f"{c.customerID}: written by {text['written_by']}, waiting for approval ({action})")
    else:
        for action in list(waiting):
            if desk.send(action, waiting[action], deliver):
                print(f"{waiting.pop(action)['customer_id']}: approved and sent")
                continue
            status = desk.status(action)["status"]
            print(f"{waiting[action]['customer_id']}: not sent, status {status}")
            if status == "rejected":
                del waiting[action]
    WAITING.write_text(json.dumps(waiting, indent=1))


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("ask", "send"):
        sys.exit(__doc__)
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 3)
