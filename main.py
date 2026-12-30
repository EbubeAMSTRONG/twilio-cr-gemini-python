import asyncio
import hashlib
import hmac
import os
from urllib.parse import parse_qsl

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import Response
from google import genai
from google.genai import types
from twilio.twiml.voice_response import Gather, VoiceResponse

from tools import make_save_ticket

load_dotenv()  # finds .env in this folder or a parent folder

REQUIRED = ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_PHONE_NUMBER", "GEMINI_API_KEY")
if missing := [key for key in REQUIRED if not os.getenv(key)]:
    raise ValueError(f"Missing in .env: {', '.join(missing)}")

PORT = int(os.getenv("PORT", "8080"))
# Secret part of the webhook URL. Twilio's trial proxies webhooks, so its request signature may not match our URL.
WEBHOOK_KEY = hmac.new(os.environ["TWILIO_AUTH_TOKEN"].encode(), b"helpdesk-webhook", hashlib.sha256).hexdigest()[:32]
REPLY_WAIT = 3.5  # seconds; Twilio's trial gives up on a webhook after 5
VOICE = {"voice": "Polly.Amy-Neural", "language": "en-GB"}
WELCOME_GREETING = "Hi, you've reached the I T helpdesk. I'll log a ticket for you. What's your name?"

SYSTEM_PROMPT = """You are an IT helpdesk triage agent on a phone call. Your replies are spoken aloud.
The caller has already been greeted and asked for their name.

Collect, one question at a time: the caller's name, the affected device, and the issue.
Ask one follow-up if you need it to judge severity, such as how many people are affected or whether they can still work.

Choose the severity yourself:
- critical: security incident, data loss, or an outage affecting many people
- high: the caller cannot work at all
- medium: work is degraded but there is a workaround
- low: minor problem, question or request

When you have all three, call save_ticket. It will ask you to read the details back to the caller.
Once the caller confirms, call save_ticket again to save the ticket.
Then tell them the ticket number digit by digit and say goodbye. Mention a text only if save_ticket says one is on its way.
Never say a ticket is saved unless save_ticket says so. If saving fails twice, say no ticket was logged and ask them to call back later.

Keep replies to one or two short sentences. Use plain words only: no markdown, lists, symbols or emojis.
Never ask for passwords. If asked about anything else, steer back to the IT issue."""

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
app = FastAPI()

# Calls in progress, by Twilio CallSid.
# shortcut: held in memory and kept if the caller hangs up early, move to a store with expiry for real traffic
calls = {}


def create_chat(call: dict):
    return client.chats.create(
        model="gemini-3.5-flash-lite",
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            tools=[make_save_ticket(call)],
        ),
    )


@app.post("/twiml/{key}")
async def twiml_endpoint(key: str, request: Request):
    """Handle every step of a call: greet, then answer each thing the caller says."""
    if not hmac.compare_digest(key.encode(), WEBHOOK_KEY.encode()):
        return Response(status_code=403)
    form = dict(parse_qsl((await request.body()).decode()))
    call_sid = form["CallSid"]
    url = f"https://{request.headers['host']}{request.url.path}"
    twiml = VoiceResponse()

    def finish(text: str):
        calls.pop(call_sid, None)
        twiml.say(text, **VOICE)
        twiml.hangup()
        return Response(str(twiml), media_type="text/xml")

    def listen(text: str):
        gather = Gather(input="speech", action=url, method="POST", action_on_empty_result=True, speech_timeout="auto", language="en-GB")
        gather.say(text, **VOICE)
        twiml.append(gather)
        return Response(str(twiml), media_type="text/xml")

    call = calls.get(call_sid)
    if call is None:
        caller = "To" if form.get("Direction", "").startswith("outbound") else "From"
        call = calls[call_sid] = {"phone": form.get(caller, "unknown"), "silences": 0, "reply": None, "ticket_id": None}
        call["chat"] = create_chat(call)
        print(f"Call started: {call_sid}")
        return listen(WELCOME_GREETING)

    if call["reply"] is None:
        speech = form.get("SpeechResult")
        if not speech:
            call["silences"] += 1
            if call["silences"] > 2:
                return finish("I still can't hear you, so I'll end the call. Goodbye.")
            return listen("Sorry, I didn't catch that. Could you say it again?")
        call["reply"] = asyncio.create_task(asyncio.to_thread(call["chat"].send_message, speech))

    done, _ = await asyncio.wait({call["reply"]}, timeout=REPLY_WAIT)
    if not done:  # Gemini is slow: keep the line alive and come back for the same reply
        twiml.say("One moment.", **VOICE)
        twiml.redirect(url, method="POST")
        return Response(str(twiml), media_type="text/xml")

    task, call["reply"] = call["reply"], None
    try:
        reply = task.result().text
    except Exception as e:
        print(f"Gemini error: {e}")
        reply = None
    if call["ticket_id"]:
        return finish(reply or f"Your ticket is saved. The number is {' '.join(call['ticket_id'])}. Goodbye.")
    return listen(reply or "Sorry, I had a problem there. Could you say that again?")


if __name__ == "__main__":
    print(f"Webhook path for Twilio: /twiml/{WEBHOOK_KEY}")
    uvicorn.run(app, host="0.0.0.0", port=PORT, access_log=False)  # access logs would record the webhook key
