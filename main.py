import sys
import time
import logging
from pathlib import Path
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import PlainTextResponse, JSONResponse, HTMLResponse
from pydantic import BaseModel

from config import get_settings
from ultravox_service import UltravoxService
from plivo_service import PlivoService
import call_store

# Force all logs to stdout
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    stream=sys.stdout,
    force=True,
)
logger = logging.getLogger(__name__)
settings = get_settings()
ultravox: UltravoxService | None = None
plivo_svc: PlivoService | None = None

DASHBOARD_PATH = Path(__file__).parent / "templates" / "dashboard.html"

# Track CallUUIDs we've already handled to prevent Plivo retry duplicates
_handled_calls: set[str] = set()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global ultravox, plivo_svc
    ultravox = UltravoxService(settings)
    plivo_svc = PlivoService(settings)
    print(f"[STARTUP] Server running on {settings.host}:{settings.port}", flush=True)
    print(f"[STARTUP] Ultravox base URL: {settings.ultravox_base_url}", flush=True)
    print(f"[STARTUP] Plivo phone: {settings.plivo_phone_number}", flush=True)
    print(f"[STARTUP] Dashboard: http://localhost:{settings.port}/", flush=True)
    print(f"[STARTUP] Waiting for calls...", flush=True)
    yield
    await ultravox.close()
    print("[SHUTDOWN] Services closed", flush=True)


app = FastAPI(
    title="Ultravox + Plivo Voice AI Agent",
    version="1.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def log_all_requests(request: Request, call_next):
    """Log every request with latency measurement."""
    start = time.perf_counter()
    print(f"\n{'='*60}", flush=True)
    print(f"[REQUEST] {request.method} {request.url}", flush=True)
    print(f"[REQUEST] Client: {request.client.host}:{request.client.port}", flush=True)
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000
    print(f"[RESPONSE] Status: {response.status_code} | Latency: {elapsed_ms:.1f}ms", flush=True)
    print(f"{'='*60}\n", flush=True)
    return response


# --- Request Models ---


class OutboundCallRequest(BaseModel):
    to: str
    system_prompt: str | None = None


class TransferCallRequest(BaseModel):
    call_uuid: str
    transfer_url: str


class UpdateAgentRequest(BaseModel):
    voice: str | None = None
    system_prompt: str | None = None
    temperature: float | None = None


# --- Dashboard ---


@app.get("/", response_class=HTMLResponse)
async def dashboard():
    return DASHBOARD_PATH.read_text()


@app.get("/api/calls-log")
async def get_calls_log():
    return call_store.get_calls()


@app.get("/api/analytics")
async def get_analytics():
    return call_store.get_analytics()


@app.get("/api/agent-config")
async def get_agent_config():
    return await ultravox.get_agent_config()


@app.patch("/api/agent-config")
async def update_agent_config(req: UpdateAgentRequest):
    return await ultravox.update_agent_config(
        voice=req.voice,
        system_prompt=req.system_prompt,
        temperature=req.temperature,
    )


@app.get("/api/voices")
async def list_voices():
    return await ultravox.list_voices()


# --- Call Endpoints ---


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/outbound-call")
async def outbound_call(req: OutboundCallRequest):
    """Trigger an outbound call. Ultravox creates the Plivo call automatically."""
    try:
        t0 = time.perf_counter()
        result = await ultravox.create_outbound_call(
            to_number=req.to,
            system_prompt=req.system_prompt,
        )
        ultravox_ms = (time.perf_counter() - t0) * 1000
        print(f">>> Outbound call Ultravox API latency: {ultravox_ms:.1f}ms", flush=True)

        call_id = result.get("callId", "unknown")
        call_store.add_call(
            call_id=call_id,
            direction="outbound",
            from_number=settings.plivo_phone_number,
            to_number=req.to,
            status="initiated",
            ultravox_latency_ms=ultravox_ms,
        )

        return {
            "callId": call_id,
            "status": "initiated",
            "latency_ms": round(ultravox_ms, 1),
        }
    except httpx.HTTPStatusError as e:
        logger.error(f"Ultravox API error: {e.response.status_code} - {e.response.text}")
        raise HTTPException(status_code=502, detail="Failed to create call via Ultravox")
    except Exception as e:
        logger.error(f"Failed to create outbound call: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.api_route("/inbound-call", methods=["GET", "POST"])
async def inbound_call(request: Request):
    """Plivo answer URL webhook. Creates Ultravox call and returns Stream XML."""
    print(f"\n>>> INBOUND CALL WEBHOOK HIT: {request.method}", flush=True)

    if request.method == "POST":
        params = await request.form()
    else:
        params = request.query_params

    call_uuid = params.get("CallUUID", "unknown")
    from_number = params.get("From", "unknown")
    to_number = params.get("To", "unknown")
    print(f">>> Call: {call_uuid} | From: {from_number} | To: {to_number}", flush=True)

    # Deduplicate — Plivo retries if response is slow
    if call_uuid in _handled_calls:
        print(f">>> Duplicate webhook for {call_uuid}, ignoring", flush=True)
        xml = plivo_svc.generate_error_xml("Please wait, connecting you now.")
        return PlainTextResponse(content=xml, media_type="application/xml")
    _handled_calls.add(call_uuid)

    try:
        print(">>> Creating Ultravox call...", flush=True)
        t0 = time.perf_counter()
        result = await ultravox.create_inbound_call()
        ultravox_ms = (time.perf_counter() - t0) * 1000
        print(f">>> Ultravox API latency: {ultravox_ms:.1f}ms", flush=True)
        print(f">>> Ultravox callId: {result.get('callId')}", flush=True)
        join_url = result.get("joinUrl")
        if not join_url:
            raise ValueError("No joinUrl in Ultravox response")

        call_store.add_call(
            call_id=result.get("callId", call_uuid),
            direction="inbound",
            from_number=from_number,
            to_number=to_number,
            status="answered",
            ultravox_latency_ms=ultravox_ms,
        )

        xml = plivo_svc.generate_stream_xml(join_url)
        print(f">>> Returning XML:\n{xml}", flush=True)
        return PlainTextResponse(content=xml, media_type="application/xml")

    except Exception as e:
        print(f">>> ERROR: {e}", flush=True)
        import traceback
        traceback.print_exc()
        _handled_calls.discard(call_uuid)

        call_store.add_call(
            call_id=call_uuid,
            direction="inbound",
            from_number=from_number,
            to_number=to_number,
            status="failed",
        )

        xml = plivo_svc.generate_error_xml()
        return PlainTextResponse(content=xml, media_type="application/xml")


@app.post("/call-status")
async def call_status(request: Request):
    """Plivo status callback. Updates call status in the log."""
    form = await request.form()
    call_uuid = form.get("CallUUID", "unknown")
    status = form.get("CallStatus", "unknown")
    print(f">>> Call status update: {call_uuid} -> {status}", flush=True)
    call_store.update_call_status(call_uuid, status)
    return JSONResponse(content={"received": True})


@app.get("/call/{call_uuid}")
async def get_call_details(call_uuid: str):
    """Get call details from Plivo."""
    try:
        details = plivo_svc.get_call_details(call_uuid)
        return details
    except Exception as e:
        logger.error(f"Failed to get call details: {e}")
        raise HTTPException(status_code=404, detail=f"Call {call_uuid} not found")


@app.post("/hangup/{call_uuid}")
async def hangup_call(call_uuid: str):
    """Hang up an active call via Plivo."""
    success = plivo_svc.hangup_call(call_uuid)
    if not success:
        raise HTTPException(status_code=404, detail="Call not found or already ended")
    return {"status": "hung_up", "call_uuid": call_uuid}


@app.post("/transfer")
async def transfer_call(req: TransferCallRequest):
    """Transfer an active call to a different URL (e.g., human agent)."""
    success = plivo_svc.transfer_call(req.call_uuid, req.transfer_url)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to transfer call")
    return {"status": "transferred", "call_uuid": req.call_uuid}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        reload=True,
    )
