# IT Helpdesk Voice Agent: Documentation

For installation and running, see the [README](README.md).

## What it does

Employees phone a number and describe their IT problem to an AI agent. The agent collects the details, decides how urgent the problem is, confirms everything with the caller and logs a ticket. There is no app or form to fill in.

## A typical call

| Step | Agent | Caller |
|---|---|---|
| 1 | Greets the caller and asks their name | "It's Sam" |
| 2 | Asks which device is affected | "My work laptop" |
| 3 | Asks what is wrong | "It won't turn on and I can't work" |
| 4 | Reads back the details and severity | "Yes, that's right" |
| 5 | Saves the ticket, reads out its number and hangs up | |

## How it works

1. A call comes in and Twilio sends a request to the app's webhook.
2. The app replies with instructions (TwiML) to speak a sentence and listen.
3. Twilio turns the caller's speech into text and sends it to the app.
4. The app passes the text to Google Gemini, which writes the next reply.
5. Steps 2 to 4 repeat until Gemini has the name, device and issue.
6. Gemini calls the app's `save_ticket` function. The first call only triggers the read-back. The second, after the caller confirms, saves the ticket.
7. The app tries to text the caller a summary, then ends the call.

## Technology

| Part | Used for |
|---|---|
| Twilio Voice (`<Gather>`, `<Say>`) | Phone calls, speech to text, text to speech |
| Google Gemini (`gemini-3.5-flash-lite`) | Conversation and severity decision |
| FastAPI (Python) | Web server that handles each step of the call |
| ngrok | Public address for the app during development |

## Severity levels

| Level | Meaning |
|---|---|
| Critical | Security incident, data loss, or an outage affecting many people |
| High | The caller cannot work at all |
| Medium | Work is degraded but there is a workaround |
| Low | Minor problem, question or request |

## Ticket format

Each ticket is a JSON file in `tickets/`:

```json
{
  "id": "HD-123456",
  "created_at": "2026-12-30T09:00:00+00:00",
  "phone": "+15550001111",
  "name": "Sam",
  "device": "work laptop",
  "issue": "Laptop won't turn on at all, preventing work.",
  "severity": "high"
}
```

## When things go wrong

| Situation | What happens |
|---|---|
| Caller is silent | The agent asks again, then ends the call after the third silence |
| Gemini is slow | The agent says "One moment" and keeps the call open |
| Gemini fails | The agent apologises and asks the caller to repeat |
| The text message fails | The ticket is still saved and the caller still hears its number |

## Security and privacy

- The webhook URL contains a secret key, and requests without it are refused.
- Account keys are kept in `.env`, which is excluded from git.
- Tickets contain names and phone numbers, so `tickets/` is excluded from git too.
- The agent is instructed never to ask for passwords.
- What the caller says is processed by Twilio and Google.

## Current limitations

- The text summary is built but has not been tested with a real message. Twilio's free trial does not allow custom texts.
- On the free trial, only verified phones can call.
- Tickets are stored as files on one computer, not in a database.
- Severity is the AI's judgement, so a person should review tickets.

## Next steps

- Text summaries on a paid Twilio account
- A web page showing tickets as they arrive
- Sending tickets to tools such as Jira or ServiceNow

## Files

| File | Purpose |
|---|---|
| `main.py` | Web server, call flow and the agent's instructions |
| `tools.py` | Saves tickets and sends the text message |
| `test_app.py` | Offline test of the whole call flow |

## Credit

Built on the [twilio-cr-gemini-python](https://github.com/rishabkumar7/twilio-cr-gemini-python) starter by rishabkumar7.
