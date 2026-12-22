from dataclasses import dataclass
from typing import Protocol

import httpx

from src.core.config import Settings
from src.services.wiro import download_output, run_model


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


class WiroSTTAdapter:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.settings = settings
        self.transport = transport

    async def validate_segment(self, text: str, confidence: float | None) -> TranscriptSegment:
        return TranscriptSegment(text=text.strip(), confidence=confidence)

    async def transcribe_audio(self, audio_bytes: bytes, audio_format: str = "wav") -> TranscriptSegment:
        if not audio_bytes:
            return TranscriptSegment(text="", confidence=None)

        async with httpx.AsyncClient(timeout=self.settings.wiro_timeout_seconds, transport=self.transport) as client:
            task = await run_model(
                client,
                self.settings,
                self.settings.wiro_stt_model,
                data={"language": "Turkish", "diarization": "false"},
                files={"inputAudio": (f"sample.{audio_format}", audio_bytes, f"audio/{audio_format}")},
            )
            payload = await self._read_result(client, task)

        return TranscriptSegment(text=self._extract_transcript(payload), confidence=None)

    async def _read_result(self, client: httpx.AsyncClient, task: dict) -> object:
        # Dokümanda transkriptin yeri belirtilmiyor: önce metin/JSON çıktı dosyası,
        # yoksa "debugoutput" alanı okunur.
        for output in task.get("outputs") or []:
            content_type = str(output.get("contenttype", ""))
            if content_type.startswith("text/") or "json" in content_type:
                response = await download_output(client, output)
                return response.json() if "json" in content_type else response.text
        return task.get("debugoutput") or ""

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
