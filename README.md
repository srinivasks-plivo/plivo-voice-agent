# Ultravox + Plivo Voice AI Agent

A voice AI agent built with [Ultravox](https://ultravox.ai) and [Plivo](https://www.plivo.com). Handles inbound and outbound phone calls powered by an AI assistant, with a web dashboard for managing calls, viewing analytics, and configuring the agent in real time.

## How It Works

```
Caller  <-->  Plivo (telephony)  <-->  Ultravox (AI voice pipeline)  <-->  Your Agent
```

- **Inbound calls** — Plivo receives the call, hits your webhook, and connects the caller to an Ultravox AI agent via audio streaming.
- **Outbound calls** — You trigger a call from the dashboard or API. Ultravox creates the call through Plivo and handles the conversation.
- **Dashboard** — A built-in web UI to view call logs, latency analytics, and edit agent settings (voice, system prompt, temperature) without restarting the server.

## Prerequisites

- Python 3.11+
- An [Ultravox](https://app.ultravox.ai) account and API key
- A [Plivo](https://console.plivo.com) account with a phone number
- [ngrok](https://ngrok.com) (or any tunneling tool) to expose your local server for Plivo webhooks

## Quickstart

### 1. Clone and install

```bash
git clone <repo-url>
cd ultravox
python3.11 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure environment variables

```bash
cp .env.example .env
```

Open `.env` and fill in your credentials:

```
ULTRAVOX_API_KEY=your-ultravox-api-key
PLIVO_AUTH_ID=your-plivo-auth-id
PLIVO_AUTH_TOKEN=your-plivo-auth-token
PLIVO_PHONE_NUMBER=+15559876543
BASE_URL=https://your-ngrok-url.ngrok-free.app
```

### 3. Import Plivo credentials into Ultravox

Ultravox needs your Plivo credentials to place outbound calls. Run this once:

```bash
curl -X PATCH https://api.ultravox.ai/api/accounts/me/telephony_config \
  -H "X-API-Key: $ULTRAVOX_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "plivo": {
      "authId": "YOUR_PLIVO_AUTH_ID",
      "authToken": "YOUR_PLIVO_AUTH_TOKEN",
      "callCreationAllowAllAgents": true
    }
  }'
```

### 4. Start the server

```bash
python main.py
```

The server runs at `http://localhost:8000`. Open it in your browser to access the dashboard.

### 5. Expose your server with ngrok

In a separate terminal:

```bash
ngrok http 8000
```

Copy the public URL (e.g. `https://abc123.ngrok-free.app`) and set it as `BASE_URL` in your `.env`.

### 6. Configure Plivo webhook

Go to your [Plivo phone number settings](https://console.plivo.com/active-phone-numbers/) and set:

- **Answer URL**: `https://<your-ngrok-url>/inbound-call` (HTTP POST)
- **Hangup URL** *(optional)*: `https://<your-ngrok-url>/call-status` (HTTP POST)

You're all set — call your Plivo number and the AI agent will answer.

## API Reference

### Dashboard & Config

| Endpoint | Method | Description |
|---|---|---|
| `/` | GET | Web dashboard |
| `/health` | GET | Health check |
| `/api/calls-log` | GET | Call history (JSON) |
| `/api/analytics` | GET | Call analytics data |
| `/api/agent-config` | GET | Current agent configuration |
| `/api/agent-config` | PATCH | Update agent voice, system prompt, or temperature |
| `/api/voices` | GET | List available Ultravox voices |

### Call Management

| Endpoint | Method | Description |
|---|---|---|
| `/outbound-call` | POST | Start an outbound call. Body: `{"to": "+1234567890"}` |
| `/inbound-call` | GET/POST | Plivo answer URL webhook (called by Plivo, not directly) |
| `/call-status` | POST | Plivo hangup/status callback |
| `/call/{uuid}` | GET | Get call details from Plivo |
| `/hangup/{uuid}` | POST | Hang up an active call |
| `/transfer` | POST | Transfer a call. Body: `{"call_uuid": "...", "transfer_url": "..."}` |

## Project Structure

```
.
├── main.py                 # FastAPI app — routes, middleware, dashboard
├── ultravox_service.py     # Ultravox API client (create calls, manage agents)
├── plivo_service.py        # Plivo SDK wrapper (XML generation, call control)
├── call_store.py           # In-memory call log and analytics
├── config.py               # Settings via pydantic-settings (reads .env)
├── templates/
│   └── dashboard.html      # Web dashboard UI
├── requirements.txt        # Python dependencies
└── .env.example            # Example environment variables
```

## Tech Stack

- **[FastAPI](https://fastapi.tiangolo.com)** — async web framework
- **[Ultravox API](https://docs.ultravox.ai)** — voice AI pipeline (STT + LLM + TTS)
- **[Plivo SDK](https://www.plivo.com/docs)** — telephony (calls, XML responses, call management)
- **[httpx](https://www.python-httpx.org)** — async HTTP client
- **[pydantic-settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/)** — typed configuration from environment variables

## License

MIT
