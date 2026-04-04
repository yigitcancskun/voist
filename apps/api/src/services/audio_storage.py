import asyncio
import hashlib
import io
import wave
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import Settings
from src.models.audio import AudioAsset


class AudioStorageService:
    def __init__(self, settings: Settings) -> None:
        self.root = Path(settings.audio_storage_path).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    async def persist_wav(
        self,
        db: AsyncSession,
        session_id: str,
        kind: str,
        audio_bytes: bytes | None,
        *,
        turn_id: int | None = None,
        mime_type: str = "audio/wav",
    ) -> AudioAsset | None:
        if not audio_bytes:
            return None

        file_dir = self.root / session_id
        file_dir.mkdir(parents=True, exist_ok=True)
        file_name = f"{kind}-{turn_id or 'session'}.wav"
        file_path = (file_dir / file_name).resolve()
        await asyncio.to_thread(file_path.write_bytes, audio_bytes)

        sample_rate, duration_ms = self._read_wav_metadata(audio_bytes)
        asset = AudioAsset(
            session_id=session_id,
            turn_id=turn_id,
            kind=kind,
            storage_backend="local",
            file_path=str(file_path),
            mime_type=mime_type,
            audio_format="wav",
            sample_rate=sample_rate,
            duration_ms=duration_ms,
            size_bytes=len(audio_bytes),
            sha256=hashlib.sha256(audio_bytes).hexdigest(),
        )
        db.add(asset)
        await db.flush()
        return asset

    def resolve_path(self, file_path: str) -> Path:
        return Path(file_path).expanduser().resolve()

    def _read_wav_metadata(self, audio_bytes: bytes) -> tuple[int | None, int | None]:
        try:
            with wave.open(io.BytesIO(audio_bytes), "rb") as wav_file:
                sample_rate = wav_file.getframerate()
                frame_count = wav_file.getnframes()
                duration_ms = int((frame_count / sample_rate) * 1000) if sample_rate else None
                return sample_rate, duration_ms
        except Exception:
            return None, None
