from dataclasses import dataclass
from typing import Protocol

import httpx

from src.core.config import Settings


@dataclass(slots=True)
class TranscriptSegment:
    text: str
    confidence: float | None


class STTAdapter(Protocol):
    async def validate_segment(self, text: str, confidence: float | None) -> TranscriptSegment: ...
    async def transcribe_audio(self, audio_bytes: bytes, audio_format: str = "wav") -> TranscriptSegment: ...


class PassthroughSTTAdapter:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def validate_segment(self, text: str, confidence: float | None) -> TranscriptSegment:
        return TranscriptSegment(text=text.strip(), confidence=confidence)

    async def transcribe_audio(self, audio_bytes: bytes, audio_format: str = "wav") -> TranscriptSegment:
        return TranscriptSegment(text="", confidence=None)


class ProviderSTTAdapter:
    def __init__(self, settings: Settings, timeout: float = 60.0) -> None:
        self.settings = settings
        self.timeout = timeout

    async def validate_segment(self, text: str, confidence: float | None) -> TranscriptSegment:
        return TranscriptSegment(text=text.strip(), confidence=confidence)

    async def transcribe_audio(self, audio_bytes: bytes, audio_format: str = "wav") -> TranscriptSegment:
        if not audio_bytes:
            return TranscriptSegment(text="", confidence=None)
        if not self.settings.provider_api_key:
            raise RuntimeError("PROVIDER_API_KEY is not configured")

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                self.settings.provider_stt_url,
                headers={"X-Api-Key": self.settings.provider_api_key},
                files={
                    "file": (
                        f"sample.{audio_format}",
                        audio_bytes,
                        f"audio/{audio_format}",
                    )
                },
            )
            response.raise_for_status()

        payload = response.json() if "application/json" in response.headers.get("content-type", "") else response.text
        transcript = self._extract_transcript(payload)
        return TranscriptSegment(text=transcript, confidence=None)

    def _extract_transcript(self, payload: object) -> str:
        if isinstance(payload, str):
            return payload.strip()
        if isinstance(payload, dict):
            for key in ("text", "transcript", "result"):
                value = payload.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
            data = payload.get("data")
            if isinstance(data, dict):
                for key in ("text", "transcript", "result"):
                    value = data.get(key)
                    if isinstance(value, str) and value.strip():
                        return value.strip()
                segments = data.get("segments")
                if isinstance(segments, list):
                    texts = [
                        segment.get("text", "").strip()
                        for segment in segments
                        if isinstance(segment, dict) and isinstance(segment.get("text"), str) and segment.get("text", "").strip()
                    ]
                    if texts:
                        return " ".join(texts)
        return ""
