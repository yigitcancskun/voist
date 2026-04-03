import json
from collections.abc import AsyncIterator

from openai import AsyncOpenAI

from src.core.config import Settings


class LLMService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client = (
            AsyncOpenAI(api_key=settings.openai_api_key, base_url=settings.openai_base_url)
            if settings.openai_api_key
            else None
        )

    async def stream_response(self, transcript: str, context: str) -> AsyncIterator[str]:
        if not self._client:
            fallback = self._fallback_response(transcript)
            for token in fallback.split():
                yield f"{token} "
            return

        stream = await self._client.responses.create(
            model=self.settings.openai_model,
            input=[
                {
                    "role": "system",
                    "content": (
                        "Turkce konusan bir cagri merkezi asistani gibi davran. "
                        "Kisa, net, empatik ve aksiyon odakli cevap ver. "
                        f"RAG baglami:\n{context}"
                    ),
                },
                {"role": "user", "content": transcript},
            ],
            stream=True,
            timeout=15.0,
        )

        async for event in stream:
            if event.type == "response.output_text.delta":
                yield event.delta

    async def score_transcript(self, transcript: str, assistant_response: str) -> tuple[int, str]:
        if not self._client:
            score = 8 if len(assistant_response.split()) < 24 else 4
            rationale = "Yerel fallback judge: yanitin kisaligi ve aksiyon odagi degerlendirildi."
            return score, rationale

        response = await self._client.responses.create(
            model=self.settings.judge_model,
            input=[
                {
                    "role": "system",
                    "content": (
                        "Bir Voice AI kalite hakemisin. Cevabi 1-10 arasi puanla. "
                        "JSON ciktisi ver: {\"score\": int, \"rationale\": str}"
                    ),
                },
                {
                    "role": "user",
                    "content": f"Kullanici: {transcript}\nAjan: {assistant_response}",
                },
            ],
            timeout=20.0,
        )
        payload = json.loads(response.output_text)
        return int(payload["score"]), str(payload["rationale"])

    def _fallback_response(self, transcript: str) -> str:
        text = transcript.lower()
        if "kart" in text and "calin" in text:
            return "Kartinizi guvenceye almak icin islemi baslattim. Simdi hizli dogrulama ile devam edecegim."
        if "acil" in text:
            return "Durumu onceliklendiriyorum. Gerekli islemi hemen baslatiyorum."
        return "Talebinizi isleme aldim. Kontrol edip en hizli sekilde devam edecegim."

