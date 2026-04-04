from pathlib import Path

import pytest

from src.core.config import Settings
from src.services.audio_storage import AudioStorageService


class FakeAsyncSession:
    def __init__(self) -> None:
        self.values = []
        self.next_id = 1

    def add(self, value):
        self.values.append(value)
        return None

    async def flush(self):
        for value in self.values:
            if getattr(value, "id", None) is None:
                value.id = self.next_id
                self.next_id += 1
        return None


def _build_test_wav() -> bytes:
    return (
        b"RIFF$\x00\x00\x00WAVEfmt "
        b"\x10\x00\x00\x00\x01\x00\x01\x00\x80>\x00\x00\x00}\x00\x00"
        b"\x02\x00\x10\x00data\x00\x00\x00\x00"
    )


@pytest.mark.asyncio
async def test_audio_storage_persists_wav_and_metadata(tmp_path: Path):
    settings = Settings(audio_storage_path=str(tmp_path))
    service = AudioStorageService(settings)
    db = FakeAsyncSession()

    asset = await service.persist_wav(
        db,
        session_id="session-1",
        kind="agent_tts",
        audio_bytes=_build_test_wav(),
        turn_id=7,
    )

    assert asset is not None
    assert asset.kind == "agent_tts"
    assert asset.turn_id == 7
    assert asset.file_path.endswith("agent_tts-7.wav")
    assert Path(asset.file_path).exists()
