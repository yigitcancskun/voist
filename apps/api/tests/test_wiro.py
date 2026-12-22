"""Wiro bağlantısını ağa çıkmadan, sahte yanıtlarla sınar."""

import hashlib
import hmac

import httpx

from src.core.config import Settings
from src.services.stt import WiroSTTAdapter
from src.services.tts import WiroTTSService
from src.services.wiro import auth_headers


def settings(**overrides) -> Settings:
    values = {"wiro_api_key": "key", "wiro_api_secret": None} | overrides
    return Settings(_env_file=None, **values)


def transport(task: dict, output_body: bytes, content_type: str, seen: list):
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.host == "cdn.test":
            return httpx.Response(200, content=output_body, headers={"content-type": content_type})
        return httpx.Response(200, json={"result": True, "errors": [], "tasklist": [task]})

    return httpx.MockTransport(handler)


def test_signature_headers_and_llm_key():
    signed = settings(wiro_api_secret="secret")
    headers = auth_headers(signed)
    expected = hmac.new(b"key", f"secret{headers['x-nonce']}".encode(), hashlib.sha256).hexdigest()

    assert headers["x-signature"] == expected
    assert signed.llm_api_key == "key:secret"
    assert settings().llm_api_key == "key"


async def test_stt_uploads_audio_and_reads_transcript():
    seen: list = []
    task = {"pexit": "0", "outputs": [{"url": "https://cdn.test/t.json", "contenttype": "application/json"}]}
    adapter = WiroSTTAdapter(settings(), transport(task, b'{"text": "kartim kayip"}', "application/json", seen))

    segment = await adapter.transcribe_audio(b"RIFF")

    assert segment.text == "kartim kayip"
    assert seen[0].url.path == "/v1/Run/openai/whisper-large-v3-turbo-turkish/sync"
    assert seen[0].headers["x-api-key"] == "key"
    assert b'name="inputAudio"' in seen[0].content
    assert "x-api-key" not in seen[1].headers


async def test_tts_returns_downloaded_wav():
    seen: list = []
    task = {"pexit": "0", "outputs": [{"url": "https://cdn.test/a.wav", "contenttype": "audio/wav"}]}
    service = WiroTTSService(settings(), transport(task, b"WAVDATA", "audio/wav", seen))

    utterance = await service.synthesize("Merhaba", route="main")

    assert utterance.provider == "wiro"
    assert utterance.audio_bytes == b"WAVDATA"


async def test_failed_tts_task_falls_back_to_silent_utterance():
    service = WiroTTSService(settings(), transport({"pexit": "1", "outputs": []}, b"", "audio/wav", []))

    utterance = await service.synthesize("Merhaba", route="main")

    assert utterance.audio_bytes is None
    assert utterance.provider == "simulator"
