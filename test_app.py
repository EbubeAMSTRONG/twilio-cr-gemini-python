"""Offline check of the call flow: python test_app.py"""
import json
import os
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

for key in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_PHONE_NUMBER", "GEMINI_API_KEY"):
    os.environ[key] = "test"

from fastapi.testclient import TestClient

import main
import tools

texts = []
tools.send_sms = lambda to, body: texts.append((to, body))


def fake_chat(call):
    """A fake Gemini that calls save_ticket every time the caller speaks."""
    save = tools.make_save_ticket(call)

    def send_message(text):
        if text == "crash":
            raise RuntimeError("Gemini down")
        if text == "slow":
            time.sleep(0.5)
        return SimpleNamespace(text=save("Zoë & Co", "laptop", text, "high"))

    return SimpleNamespace(send_message=send_message)


main.create_chat = fake_chat
main.REPLY_WAIT = 0.2

with tempfile.TemporaryDirectory() as folder, TestClient(main.app, base_url="https://example.test") as http:
    tools.TICKETS_DIR = Path(folder)

    def step(sid, speech="", key=main.WEBHOOK_KEY, **extra):
        form = {"CallSid": sid, "From": "+15550001111", "To": "+15552223333", "SpeechResult": speech, **extra}
        return http.post(f"/twiml/{key}", data=form)

    assert step("CA1", key="wrong").status_code == 403

    # Greeting, Gemini failure, slow reply with read-back, then save and hang up
    first = step("CA1").text
    assert "helpdesk" in first and f'action="https://example.test/twiml/{main.WEBHOOK_KEY}"' in first
    assert "had a problem" in step("CA1", "crash").text
    assert "<Redirect" in step("CA1", "slow").text
    time.sleep(0.5)
    assert "Not saved yet" in step("CA1").text and not texts
    last = step("CA1", "It will not turn on").text
    assert "on its way" in last and "<Hangup" in last and "CA1" not in main.calls

    [path] = Path(folder).glob("*.json")
    ticket = json.loads(path.read_text(encoding="utf-8"))
    assert (ticket["name"], ticket["severity"], ticket["phone"]) == ("Zoë & Co", "high", "+15550001111")
    assert len(texts) == 1 and texts[0][0] == "+15550001111" and ticket["id"] in texts[0][1]

    # Silence ends the call; an outbound call records the person called
    step("CA2", Direction="outbound-api")
    assert main.calls["CA2"]["phone"] == "+15552223333"
    assert "<Gather" in step("CA2").text and "<Gather" in step("CA2").text
    assert "<Hangup" in step("CA2").text

    # Bad severity is refused, and a failed text still leaves a saved ticket
    def broken_sms(to, body):
        raise RuntimeError("no SMS")

    tools.send_sms = broken_sms
    save = tools.make_save_ticket({"phone": "+1", "ticket_id": None})
    assert "Not saved" in save("A", "b", "c", "urgent")
    save("A", "b", "c", "low")
    assert "could not be sent" in save("A", "b", "c", "low")
    assert len(list(Path(folder).glob("*.json"))) == 2

print("OK")
