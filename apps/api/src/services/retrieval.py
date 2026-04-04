from dataclasses import dataclass

from src.core.config import Settings


@dataclass(slots=True)
class RetrievalContext:
    snippets: list[str]

    def to_prompt(self) -> str:
        if not self.snippets:
            return "Ek baglam yok."
        return "\n".join(f"- {snippet}" for snippet in self.snippets)


class RetrievalService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def fetch_context(self, transcript: str) -> RetrievalContext:
        text = transcript.lower()
        snippets: list[str] = []
        if "kart" in text or "calin" in text:
            snippets.append("Finansal risk durumlarında önce güvence sağla, sonra doğrulama iste.")
        if "acil" in text:
            snippets.append("Yüksek aciliyet durumlarında ilk cümle aksiyon odaklı ve kısa olmalı.")
        if any(keyword in text for keyword in ("kart", "hesap", "havale", "eft", "şifre", "sifre", "işlem", "islem")):
            snippets.append("Bankacılık akışında güvenlik, işlem durumu ve müşteri güveni önceliklidir.")
        if any(keyword in text for keyword in ("çalındı", "calindi", "şüpheli", "supheli", "dolandırıcılık", "dolandiricilik")):
            snippets.append("Dolandırıcılık veya kart riski çağrılarında ilk adım koruma veya blokaj sürecini başlatmaktır.")
        return RetrievalContext(snippets=snippets[: self.settings.rag_context_limit])
