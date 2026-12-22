from dataclasses import dataclass
import logging

import httpx

from src.core.config import Settings
from src.services.wiro import download_output, run_model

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


class WiroTTSService:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.settings = settings
        self.transport = transport

    async def synthesize(self, text: str, route: str) -> SynthesizedUtterance:
        model = self.settings.wiro_tts_model
        try:
            async with httpx.AsyncClient(timeout=self.settings.wiro_timeout_seconds, transport=self.transport) as client:
                task = await run_model(
                    client,
                    self.settings,
                    model,
                    json={"prompt": text, "sampleRate": "48000"},
                )
                response = await download_output(client, task["outputs"][0])
        except Exception:
            logger.exception("tts.synthesize_failed route=%s model=%s", route, model)
            return SynthesizedUtterance(text=text, route=route)

        logger.info("tts.synthesize_ok route=%s model=%s bytes=%s", route, model, len(response.content))
        return SynthesizedUtterance(
            text=text,
            route=route,
            audio_bytes=response.content,
            content_type=response.headers.get("content-type", "audio/wav"),
            provider="wiro",
        )
