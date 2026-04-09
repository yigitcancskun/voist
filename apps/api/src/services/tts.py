from dataclasses import dataclass
import logging

import httpx

from src.core.config import Settings

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class SynthesizedUtterance:
    text: str
    route: str
    audio_bytes: bytes | None = None
    content_type: str | None = None
    latency_ms: int | None = None
    provider: str = "simulator"


class TTSSimulator:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings

    async def synthesize(self, text: str, route: str) -> SynthesizedUtterance:
        return SynthesizedUtterance(text=text, route=route)


class ProviderTTSService:
    def __init__(self, settings: Settings, timeout: float = 60.0) -> None:
        self.settings = settings
        self.timeout = timeout

    async def synthesize(self, text: str, route: str) -> SynthesizedUtterance:
        if not self.settings.provider_api_key:
            return SynthesizedUtterance(text=text, route=route, provider="simulator")

        model_id = self.settings.provider_tts_avaz2_model_id or self.settings.provider_tts_model_id
        params: dict[str, object] = {
            "speaker_id": self.settings.provider_tts_speaker_id,
            "diffusion_steps": self.settings.provider_tts_diffusion_steps,
            "embedding_scale": self.settings.provider_tts_embedding_scale,
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    self.settings.provider_tts_url,
                    headers={
                        "Content-Type": "application/json",
                        "X-API-Key": self.settings.provider_api_key,
                    },
                    json={
                        "model_id": model_id,
                        "text": text,
                        "params": params,
                    },
                )
                response.raise_for_status()
        except Exception as exc:
            logger.exception("tts.synthesize_failed route=%s model_id=%s", route, model_id, exc_info=exc)
            return SynthesizedUtterance(text=text, route=route, provider="simulator")

        logger.info(
            "tts.synthesize_ok route=%s model_id=%s provider=%s status=%s bytes=%s content_type=%s",
            route,
            model_id,
            "provider",
            response.status_code,
            len(response.content),
            response.headers.get("content-type", "audio/wav"),
        )

        return SynthesizedUtterance(
            text=text,
            route=route,
            audio_bytes=response.content,
            content_type=response.headers.get("content-type", "audio/wav"),
            latency_ms=None,
            provider="provider",
        )
