import logging
import plivo
from plivo.xml import ResponseElement, StreamElement, SpeakElement, HangupElement

from config import Settings

logger = logging.getLogger("uvicorn.error")


class PlivoService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.client = plivo.RestClient(
            auth_id=settings.plivo_auth_id,
            auth_token=settings.plivo_auth_token,
        )

    def generate_stream_xml(self, join_url: str) -> str:
        """Generate Plivo XML to connect a call to Ultravox via AudioStream."""
        response = ResponseElement()
        response.add(
            StreamElement(
                join_url,
                keepCallAlive=True,
                bidirectional=True,
            )
        )
        return response.to_string()

    def generate_error_xml(self, message: str = "Sorry, we are experiencing technical difficulties. Please try again later.") -> str:
        """Generate Plivo XML for error fallback."""
        response = ResponseElement()
        response.add(SpeakElement(message))
        response.add(HangupElement())
        return response.to_string()

    def get_call_details(self, call_uuid: str) -> dict:
        """Get call details from Plivo by CallUUID."""
        response = self.client.calls.get(call_uuid)
        return {
            "call_uuid": response.call_uuid,
            "from_number": response.from_number,
            "to_number": response.to_number,
            "status": response.call_status,
            "direction": response.call_direction,
            "duration": response.call_duration,
            "bill_duration": response.bill_duration,
            "end_time": response.end_time,
        }

    def hangup_call(self, call_uuid: str) -> bool:
        """Hang up an active Plivo call."""
        try:
            self.client.calls.delete(call_uuid)
            logger.info(f"Hung up call {call_uuid}")
            return True
        except plivo.exceptions.ResourceNotFoundError:
            logger.warning(f"Call {call_uuid} not found (may have already ended)")
            return False

    def transfer_call(self, call_uuid: str, transfer_url: str) -> bool:
        """Transfer an active call to a different URL (e.g., human agent queue)."""
        try:
            self.client.calls.update(
                call_uuid,
                legs="aleg",
                aleg_url=transfer_url,
                aleg_method="POST",
            )
            logger.info(f"Transferred call {call_uuid} to {transfer_url}")
            return True
        except Exception as e:
            logger.error(f"Failed to transfer call {call_uuid}: {e}")
            return False

    def validate_signature(self, uri: str, nonce: str, signature: str) -> bool:
        """Validate Plivo webhook signature for request authenticity."""
        return plivo.utils.validate_v3_signature(
            method="POST",
            uri=uri,
            nonce=nonce,
            auth_token=self.settings.plivo_auth_token,
            user_signature=signature,
        )
