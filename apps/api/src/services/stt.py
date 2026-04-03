from dataclasses import dataclass
from typing import Protocol

from src.core.config import Settings


@dataclass(slots=True)
class TranscriptSegment:
    text: str
    confidence: float | None


class STTAdapter(Protocol):
    async def validate_segment(self, text: str, confidence: float | None) -> TranscriptSegment: ...


class PassthroughSTTAdapter:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def validate_segment(self, text: str, confidence: float | None) -> TranscriptSegment:
        return TranscriptSegment(text=text.strip(), confidence=confidence)

