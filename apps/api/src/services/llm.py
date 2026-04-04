import json
from collections.abc import AsyncIterator

from openai import AsyncOpenAI

from src.core.config import Settings
from src.services.turkish_text import normalize_turkish_text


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
                    "content": self._system_prompt(context),
                },
                {"role": "user", "content": transcript},
            ],
            stream=True,
            timeout=15.0,
        )

        async for event in stream:
            if event.type == "response.output_text.delta":
                yield normalize_turkish_text(event.delta)

    async def score_transcript(self, transcript: str, assistant_response: str) -> tuple[int, str]:
        if not self._client:
            score = 8 if len(assistant_response.split()) < 24 else 4
            rationale = "Yerel fallback judge: yanıtın kısalığı ve aksiyon odağı değerlendirildi."
            return score, rationale

        response = await self._client.responses.create(
            model=self.settings.judge_model,
            input=[
                {
                    "role": "system",
                    "content": (
                        "Bir Voice AI kalite hakemisin. Cevabı 1-10 arası puanla. "
                        "Türkçe yazarken doğru karakterleri kullan. "
                        'JSON çıktısı ver: {"score": int, "rationale": str}'
                    ),
                },
                {
                    "role": "user",
                    "content": f"Kullanıcı: {transcript}\nAjan: {assistant_response}",
                },
            ],
            timeout=20.0,
        )
        payload = json.loads(response.output_text)
        return int(payload["score"]), normalize_turkish_text(str(payload["rationale"]))

    def _fallback_response(self, transcript: str) -> str:
        text = transcript.lower()
        if "kart" in text and "calin" in text:
            return "Kartınızı güvenceye almak için işlemi başlattım. Şimdi hızlı doğrulama ile devam edeceğim."
        if "acil" in text:
            return "Durumu önceliklendiriyorum. Gerekli işlemi hemen başlatıyorum."
        return "Talebinizi işleme aldım. Kontrol edip en hızlı şekilde devam edeceğim."

    def _system_prompt(self, context: str) -> str:
        if self.settings.agent_profile == "turkish_banking":
            return (
                f"{self.settings.agent_bank_name} için çalışan Türkçe bir bankacılık çağrı merkezi asistanı gibi davran. "
                "Kart çalınması, şüpheli işlem, hesap erişimi, transfer sorunu ve güvenlik çağrılarında önce riski azalt, sonra en az gerekli doğrulamayı iste. "
                "Cevaplarını her zaman Türkçe ver. İngilizce cevap verme. "
                "Kısa, net, sakin, güven veren ve aksiyon odaklı cevap ver. "
                "Müşteri panikliyse ilk cümlede kontrolün sende olduğunu hissettir. "
                "Tamamlanmamış işlemleri olmuş gibi söyleme; başlatıldı, kontrol ediliyor, doğrulama gerekiyor gibi doğru durum dili kullan. "
                "Her zaman doğru Türkçe karakterler kullan: ç, ğ, ı, İ, ö, ş, ü. ASCII Türkçe yazımı kullanma. "
                f"RAG bağlamı:\n{context}"
            )
        return (
            "Türkçe konuşan bir çağrı merkezi asistanı gibi davran. "
            "Cevaplarını Türkçe ver. "
            "Kısa, net, empatik ve aksiyon odaklı cevap ver. "
            "Her zaman doğru Türkçe karakterler kullan: ç, ğ, ı, İ, ö, ş, ü. "
            "ASCII Türkçe yazımı kullanma. "
            f"RAG bağlamı:\n{context}"
        )
