"""Wiro Run API için küçük bir istemci: https://wiro.ai/docs/run-a-model"""

import hashlib
import hmac
import time

import httpx

from src.core.config import Settings


class WiroError(RuntimeError):
    pass


def auth_headers(settings: Settings) -> dict[str, str]:
    if not settings.wiro_api_key:
        raise WiroError("WIRO_API_KEY is not configured")
    headers = {"x-api-key": settings.wiro_api_key}
    if settings.wiro_api_secret:
        nonce = str(int(time.time()))
        headers["x-nonce"] = nonce
        headers["x-signature"] = hmac.new(
            settings.wiro_api_key.encode(),
            f"{settings.wiro_api_secret}{nonce}".encode(),
            hashlib.sha256,
        ).hexdigest()
    return headers


async def run_model(client: httpx.AsyncClient, settings: Settings, model: str, **request) -> dict:
    """Modeli çalıştırır, bitmesini bekler ve görev kaydını döndürür."""
    response = await client.post(
        f"{settings.wiro_api_url}/Run/{model}/sync",
        headers=auth_headers(settings),
        **request,
    )
    response.raise_for_status()
    payload = response.json()

    tasks = payload.get("tasklist") or []
    if not tasks or str(tasks[0].get("pexit")) != "0":
        detail = payload.get("errors") or (tasks[0].get("debugerror") if tasks else None)
        raise WiroError(f"Wiro task failed for {model}: {detail}")
    return tasks[0]


async def download_output(client: httpx.AsyncClient, output: dict) -> httpx.Response:
    # Çıktı adresi CDN'de; anahtar gönderilmez.
    response = await client.get(output["url"])
    response.raise_for_status()
    return response
