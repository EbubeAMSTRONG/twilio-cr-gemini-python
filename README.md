# IT Helpdesk Voice Agent

Call a Twilio number and an AI agent logs an IT ticket. It collects your name, device and issue, picks a severity, reads it all back, saves the ticket as JSON and texts you a summary.

Built with Twilio `<Gather>` and `<Say>` (speech), Google Gemini (conversation) and FastAPI. Based on [twilio-cr-gemini-python](https://github.com/rishabkumar7/twilio-cr-gemini-python).

## Before you start

- Python 3.10+
- A Twilio account. A free trial works for calls, with the limits below.
- A [Gemini API key](https://aistudio.google.com/app/apikey). The free tier allowed 15 requests a minute when tested, and a call uses about 6.
- [ngrok](https://ngrok.com) with a free account

## Free trial limits

From Twilio's [voice](https://www.twilio.com/docs/usage/trials/try-out-voice) and [SMS](https://www.twilio.com/docs/usage/trials/try-out-sms) trial docs:

- Calls work only with phone numbers you have verified, in your own country
- 10 steps and 10 minutes per call, 75 minutes in total
- **No custom SMS**, so the summary text fails until you upgrade. The ticket is still saved and the caller still hears the ticket number.

After upgrading, buy a number with Voice and SMS and put it in `TWILIO_PHONE_NUMBER`. The code stays the same.

## Setup (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
```

On macOS or Linux, use `.venv/bin/python` instead of `.\.venv\Scripts\python`.

Copy `.env.example` to `.env`, here or in the parent folder, and fill in the four values.

## Run

```powershell
.\.venv\Scripts\python main.py
```

In a second terminal:

```powershell
ngrok http 8080
```

The app prints a webhook path like `/twiml/3f9a...` when it starts. Your webhook URL is `https://<your-ngrok-domain>` followed by that path. Keep it private: the last part is a key that stops strangers using your app.

- **Free trial:** in the Twilio Console, go to Communications > Voice > Overview > **Try out Voice**. Select **Inbound**, choose your verified phone, pick the **Custom** test scenario, enter the webhook URL and save. Then call the trial number shown.
- **Upgraded account:** open your number's Voice configuration, set "A call comes in" to **Webhook**, the webhook URL, **HTTP POST**, and save. Then call the number.

Tickets are saved to `tickets/HD-xxxxxx.json`.

## Test

```powershell
.\.venv\Scripts\python test_app.py
```

This runs offline and makes no Twilio or Gemini requests.

## Deploy

Use any Python host with HTTPS:

- Build: `pip install -r requirements.txt`
- Start: `python main.py` (reads `PORT` if the host sets it)
- Set the four `.env` values as environment variables
- Run a single instance, because calls in progress are held in memory
- Attach a persistent disk for `tickets/`, or tickets are lost on redeploy

Then point the Twilio webhook at `https://<your-host>` followed by the webhook path. The path only changes if your Twilio auth token does.

## Troubleshooting

| Problem | Check |
|---|---|
| Twilio reports a 403 | The webhook URL must include the full path the app printed |
| Twilio reports a 404 or 502 | The app and ngrok must both be running, and the ngrok domain must match |
| Ticket saved but no text | Expected on a trial. Otherwise check the `SMS failed` log line, the number's SMS capability and Twilio's SMS geo permissions |
| Agent keeps saying it had a problem | The log line `Gemini error`; 429 means the rate limit |
