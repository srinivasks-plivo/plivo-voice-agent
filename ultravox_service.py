import logging
import time
import httpx
from config import Settings

logger = logging.getLogger(__name__)


class UltravoxService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.client = httpx.AsyncClient(
            base_url=settings.ultravox_base_url,
            headers={
                "X-API-Key": settings.ultravox_api_key,
                "Content-Type": "application/json",
            },
            timeout=30.0,
        )
        self.agent_id: str | None = None

    async def ensure_agent(self) -> str:
        """Find or create the Ultravox agent. Returns agent_id."""
        if self.agent_id:
            return self.agent_id

        # Check if agent already exists — reuse it
        response = await self.client.get("/api/agents")
        response.raise_for_status()
        data = response.json()
        agents = data.get("results", [])

        for agent in agents:
            if agent.get("name") == self.settings.ultravox_agent_name:
                self.agent_id = agent["agentId"]
                print(f">>> Reusing existing agent: {self.agent_id}", flush=True)
                return self.agent_id

        # Create new agent only if none exists
        payload = {
            "name": self.settings.ultravox_agent_name,
            "callTemplate": {
                "voice": self.settings.ultravox_voice,
                "systemPrompt": self.settings.system_prompt,
                "temperature": self.settings.ultravox_temperature,
            },
        }
        response = await self.client.post("/api/agents", json=payload)
        response.raise_for_status()
        result = response.json()
        self.agent_id = result["agentId"]
        print(f">>> Created new agent: {self.agent_id}", flush=True)
        return self.agent_id

    async def create_inbound_call(self) -> dict:
        """Create an Ultravox call for an inbound Plivo call via the agent. Returns joinUrl and latency."""
        agent_id = await self.ensure_agent()
        payload = {
            "medium": {"plivo": {}},
        }
        t0 = time.perf_counter()
        response = await self.client.post(
            f"/api/agents/{agent_id}/calls", json=payload
        )
        response.raise_for_status()
        api_latency_ms = (time.perf_counter() - t0) * 1000
        result = response.json()
        result["_api_latency_ms"] = api_latency_ms
        logger.info(f"Created inbound call: {result.get('callId')}")
        logger.debug(f"Ultravox response: {result}")
        return result

    async def create_outbound_call(
        self, to_number: str, system_prompt: str | None = None
    ) -> dict:
        """Create an outbound call. Ultravox places the Plivo call automatically."""
        agent_id = await self.ensure_agent()
        payload = {
            "medium": {
                "plivo": {
                    "outgoing": {
                        "to": to_number,
                        "from": self.settings.plivo_phone_number,
                    }
                }
            },
        }
        t0 = time.perf_counter()
        response = await self.client.post(
            f"/api/agents/{agent_id}/calls", json=payload
        )
        response.raise_for_status()
        api_latency_ms = (time.perf_counter() - t0) * 1000
        result = response.json()
        result["_api_latency_ms"] = api_latency_ms
        logger.info(f"Created outbound call: {result.get('callId')}")
        return result

    async def get_agent_config(self) -> dict:
        """Get the current agent configuration."""
        agent_id = await self.ensure_agent()
        response = await self.client.get(f"/api/agents/{agent_id}")
        response.raise_for_status()
        data = response.json()
        ct = data.get("callTemplate", {})
        return {
            "agent_id": data.get("agentId"),
            "name": data.get("name"),
            "voice": ct.get("voice", ""),
            "system_prompt": ct.get("systemPrompt", ""),
            "temperature": ct.get("temperature", 0.4),
        }

    async def update_agent_config(self, voice: str | None = None, system_prompt: str | None = None, temperature: float | None = None) -> dict:
        """Update the agent's voice, prompt, or temperature. Recreates the agent."""
        # Delete current agent
        if self.agent_id:
            await self.client.delete(f"/api/agents/{self.agent_id}")
            self.agent_id = None

        # Update settings for the new agent
        if system_prompt is not None:
            self.settings.system_prompt = system_prompt
        if voice is not None:
            self.settings.ultravox_voice = voice
        if temperature is not None:
            self.settings.ultravox_temperature = temperature

        # Recreate
        await self.ensure_agent()
        return await self.get_agent_config()

    async def list_voices(self) -> list[dict]:
        """List available Ultravox voices."""
        response = await self.client.get("/api/voices")
        response.raise_for_status()
        data = response.json()
        return [
            {"name": v.get("name", ""), "description": v.get("description", "")}
            for v in data.get("results", [])
        ]

    async def get_call(self, call_id: str) -> dict:
        """Get call details by Ultravox call ID."""
        response = await self.client.get(f"/api/calls/{call_id}")
        response.raise_for_status()
        return response.json()

    async def close(self):
        await self.client.aclose()
