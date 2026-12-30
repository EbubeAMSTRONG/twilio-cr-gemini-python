"""Ticket storage and SMS, called by Gemini during a call."""
import json
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path

from twilio.rest import Client

# shortcut: one JSON file per ticket on local disk, move to a database when the host's disk is not persistent
TICKETS_DIR = Path(__file__).parent / "tickets"
SEVERITIES = ("low", "medium", "high", "critical")


def send_sms(to: str, body: str) -> None:
    client = Client(os.environ["TWILIO_ACCOUNT_SID"], os.environ["TWILIO_AUTH_TOKEN"])
    client.messages.create(to=to, from_=os.environ["TWILIO_PHONE_NUMBER"], body=body)


def make_save_ticket(call: dict):
    """Build the save_ticket tool for one call. Sets call["ticket_id"] once saved."""
    read_back = False

    # severity is a plain str because google-genai fails to call tools with Literal parameters
    def save_ticket(name: str, device: str, issue: str, severity: str) -> str:
        """Save the helpdesk ticket and text the caller a summary. The first call only requests a read-back; call again after the caller confirms.

        Args:
            name: Caller's name.
            device: Affected device or system.
            issue: One-sentence description of the problem.
            severity: One of low, medium, high, critical.
        """
        nonlocal read_back
        if call["ticket_id"]:
            return f"Ticket {call['ticket_id']} was already saved for this call."
        if severity not in SEVERITIES:
            return f"Not saved. Severity must be one of: {', '.join(SEVERITIES)}."
        # The model tends to skip confirmation when only the prompt asks for it
        if not read_back:
            read_back = True
            return "Not saved yet. Read the details and severity back in one sentence, ask if they are right, and wait for the caller's answer."

        ticket_id = f"HD-{secrets.randbelow(10**6):06}"
        ticket = {
            "id": ticket_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "phone": call["phone"],
            "name": name,
            "device": device,
            "issue": issue,
            "severity": severity,
        }
        TICKETS_DIR.mkdir(exist_ok=True)
        with open(TICKETS_DIR / f"{ticket_id}.json", "x", encoding="utf-8") as f:
            json.dump(ticket, f, indent=2, ensure_ascii=False)
        call["ticket_id"] = ticket_id
        print(f"Saved ticket {ticket_id} ({severity})")

        try:
            send_sms(call["phone"], f"IT Helpdesk ticket {ticket_id}\nName: {name}\nDevice: {device}\nIssue: {issue}\nSeverity: {severity}")
        except Exception as e:  # the ticket is already saved, so a failed text must not end the call
            print(f"SMS failed for {ticket_id}: {e}")
            return f"Ticket {ticket_id} saved, but the text message could not be sent."
        return f"Ticket {ticket_id} saved and a text summary is on its way."

    return save_ticket
