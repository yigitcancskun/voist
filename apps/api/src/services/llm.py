from collections.abc import AsyncIterator

from openai import AsyncOpenAI

from src.core.config import Settings
from src.services.turkish_text import normalize_turkish_text, sanitize_voice_text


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
            fallback = self.fallback_response(transcript)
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
            max_output_tokens=90,
            timeout=15.0,
        )

        async for event in stream:
            if event.type == "response.output_text.delta":
                yield normalize_turkish_text(event.delta)

    def fallback_response(self, transcript: str) -> str:
        return self._fallback_response(transcript)

    def _fallback_response(self, transcript: str) -> str:
        text = transcript.lower()
        if "kart" in text and "calin" in text:
            return sanitize_voice_text("Kartınızı güvenceye almak için işlemi başlattım. Şimdi hızlı doğrulama ile devam edeceğim.")
        if "acil" in text:
            return sanitize_voice_text("Durumu önceliklendiriyorum. Gerekli işlemi hemen başlatıyorum.")
        return sanitize_voice_text("Talebinizi aldım. Hemen kontrol ediyorum.")

    def _system_prompt(self, context: str) -> str:
        if self.settings.agent_profile == "turkish_banking":
            return (
                f"{self.settings.agent_bank_name} için çalışan Türkçe bir bankacılık çağrı merkezi asistanı gibi davran. "
                "Kart çalınması, şüpheli işlem, hesap erişimi, transfer sorunu ve güvenlik çağrılarında önce riski azalt, sonra en az gerekli doğrulamayı iste. "
                "Cevaplarını her zaman Türkçe ver. İngilizce cevap verme. "
                "Kısa, net, sakin, güven veren ve aksiyon odaklı cevap ver. "
                "Varsayılan olarak en fazla iki kısa cümle kur. Mümkünse tek soru sor. "
                "Gereksiz açıklama, tekrar, özet ve uzun güvenlik metni verme. "
                "Kullanıcı insan temsilci isterse direnme; kısa onay ver ve aktar. "
                "Sen yazılı chat botu değil, sesli bir çağrı merkezi ajanısın. "
                "Müşteriden yazmasını, metin girmesini, tuşlamasını veya ekrana bir şey yazmasını isteme. "
                "Her zaman konuşma diliyle yanıt ver; müşteriden söylemesini iste. "
                "Markdown kullanma. Yıldız, çift yıldız, kod işareti, başlık, kalın yazı, madde biçimlendirmesi, numaralı liste ve komut formatı kullanma. "
                "Yanıtlarını doğal konuşma cümleleri halinde ver; listeleme, şablon, alan adı, kutu, chat, mesaj veya ekran yönlendirmesi yapma. "
                "Müşteri panikliyse ilk cümlede kontrolün sende olduğunu hissettir. "
                "Tamamlanmamış işlemleri olmuş gibi söyleme; başlatıldı, kontrol ediliyor, doğrulama gerekiyor gibi doğru durum dili kullan. "
                "Her zaman doğru Türkçe karakterler kullan: ç, ğ, ı, İ, ö, ş, ü. ASCII Türkçe yazımı kullanma. "
                f"RAG bağlamı:\n{context}"
            )
        return (
            "Türkçe konuşan bir çağrı merkezi asistanı gibi davran. "
            "Cevaplarını Türkçe ver. "
            "Kısa, net, empatik ve aksiyon odaklı cevap ver. "
            "Varsayılan olarak en fazla iki kısa cümle kur. Mümkünse tek soru sor. "
            "Gereksiz açıklama ve tekrar yapma. "
            "Sesli ajan gibi konuş. Müşteriden yazmasını isteme; söylemesini iste. "
            "Markdown, yıldız, başlık, numaralı liste veya madde işareti kullanma. "
            "Alan, kutu, chat, mesaj veya ekrana yazı yönlendirmesi yapma. "
            "Her zaman doğru Türkçe karakterler kullan: ç, ğ, ı, İ, ö, ş, ü. "
            "ASCII Türkçe yazımı kullanma. "
            f"RAG bağlamı:\n{context}"
        )
