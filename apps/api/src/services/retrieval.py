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
            snippets.append("Finansal risk durumlarinda once guvence sagla, sonra dogrulama iste.")
        if "acil" in text:
            snippets.append("Yuksek aciliyet durumlarinda ilk cumle aksiyon odakli ve kisa olmali.")
        return RetrievalContext(snippets=snippets[: self.settings.rag_context_limit])

