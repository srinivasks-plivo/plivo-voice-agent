# Plivo Voice Agent with Ultravox

AI-powered voice agent for Plivo using [Ultravox](https://ultravox.ai) — handles inbound and outbound calls with a web dashboard for call logs, analytics, and agent configuration.

## Features

- **Inbound Calls** — Plivo webhook answers calls and connects to Ultravox AI agent via AudioStream
- **Outbound Calls** — Trigger calls from the dashboard, Ultravox places them via Plivo
- **Web Dashboard** — Call logs, analytics (latency charts, status breakdown), and live agent config editor
- **Agent Config** — Change voice, system prompt, and temperature from the dashboard without restarting
- **Latency Tracking** — Measures Ultravox API latency for every call

## Tech Stack

- **FastAPI** — Python web server
- **Ultravox API** — Hosted voice AI pipeline (STT + LLM + TTS)
- **Plivo SDK** — Telephony (calls, XML, call management)
- **httpx** — Async HTTP client for Ultravox API

## Setup

### Prerequisites

- Python 3.11+
- [Ultravox account](https://app.ultravox.ai) with API key
- [Plivo account](https://console.plivo.com) with a phone number
- Plivo credentials imported in Ultravox dashboard ([via API](https://docs.ultravox.ai/api-reference/accounts/accounts-me-telephony-config-partial-update))

### Install

```bash
python3.11 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### Configure

```bash
cp .env.example .env
```

Edit `.env` with your credentials:

```
ULTRAVOX_API_KEY=your-ultravox-api-key
PLIVO_AUTH_ID=your-plivo-auth-id
PLIVO_AUTH_TOKEN=your-plivo-auth-token
PLIVO_PHONE_NUMBER=+1XXXXXXXXXX
```

### Import Plivo Credentials to Ultravox

Ultravox needs your Plivo credentials to place outbound calls:

```bash
curl -X PATCH https://api.ultravox.ai/api/accounts/me/telephony_config \
  -H "X-API-Key: YOUR_ULTRAVOX_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "plivo": {
      "authId": "YOUR_PLIVO_AUTH_ID",
      "authToken": "YOUR_PLIVO_AUTH_TOKEN",
      "callCreationAllowAllAgents": true
    }
  }'
```

### Run

```bash
python main.py
```

Dashboard: http://localhost:8000

### Plivo Configuration

Set your Plivo phone number's **Answer URL** to:

```
https://<your-public-url>/inbound-call (POST)
```

For local development, use ngrok:

```bash
ngrok http 8000
```

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Web dashboard |
| `/health` | GET | Health check |
| `/outbound-call` | POST | Initiate outbound call `{"to": "+1..."}` |
| `/inbound-call` | GET/POST | Plivo answer URL webhook |
| `/call-status` | POST | Plivo status callback |
| `/call/{uuid}` | GET | Get call details from Plivo |
| `/hangup/{uuid}` | POST | Hang up active call |
| `/transfer` | POST | Transfer call `{"call_uuid": "...", "transfer_url": "..."}` |
| `/api/calls-log` | GET | Call log JSON |
| `/api/analytics` | GET | Analytics data |
| `/api/agent-config` | GET/PATCH | Get or update agent voice, prompt, temperature |
| `/api/voices` | GET | List available Ultravox voices |

## Deploy (Fly.io)

```bash
flyctl auth login
flyctl launch
flyctl secrets set \
  ULTRAVOX_API_KEY=xxx \
  PLIVO_AUTH_ID=xxx \
  PLIVO_AUTH_TOKEN=xxx \
  PLIVO_PHONE_NUMBER=+1xxx
flyctl deploy
```

Then update Plivo answer URL to `https://your-app.fly.dev/inbound-call`.
