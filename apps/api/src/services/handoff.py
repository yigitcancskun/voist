from dataclasses import dataclass
import unicodedata


@dataclass(slots=True)
class HandoffDecision:
    triggered: bool
    reason: str | None = None


class HandoffService:
    def evaluate(self, transcript: str | None = None) -> HandoffDecision:
        normalized = self._normalize(transcript)
        if not normalized:
            return HandoffDecision(False, None)
        if self._has_escalation_intent(normalized):
            return HandoffDecision(True, "Customer requested human escalation")
        return HandoffDecision(False, None)

    def _has_escalation_intent(self, normalized: str) -> bool:
        if any(signal in normalized for signal in self._escalation_signals()):
            return True
        # Partial utterance support for realtime handoff commits.
        representative_terms = (
            "temsilci",
            "musteri temsilci",
            "canli temsilci",
            "operator",
            "yetkili",
            "amir",
            "yonetici",
            "insan",
            "canli destek",
        )
        transfer_terms = ("bag", "aktar", "devret")
        if any(term in normalized for term in representative_terms) and any(term in normalized for term in transfer_terms):
            return True
        return False

    def _escalation_signals(self) -> tuple[str, ...]:
        return (
            "ustune bagla",
            "hemen ustune bagla",
            "beni ustune bagla",
            "temsilciye bagla",
            "temsilciye baglan",
            "musteri temsilcisine bagla",
            "musteri temsilcisine baglan",
            "canli temsilciye bagla",
            "canli temsilciye baglan",
            "canliya bagla",
            "canliya baglan",
            "operatore bagla",
            "operatora bagla",
            "operatore baglan",
            "operatora baglan",
            "yetkiliye bagla",
            "yetkiliye baglan",
            "amire bagla",
            "amire baglan",
            "yoneticine bagla",
            "yoneticine baglan",
            "insana bagla",
            "insanla konusmak istiyorum",
            "biriyle konusmak istiyorum",
            "canli destek istiyorum",
            "beni aktar",
            "aktar beni",
            "aktar artik",
            "hemen aktar",
            "beni temsilciye aktar",
            "beni canliya aktar",
            "beni yetkiliye aktar",
            "beni musteri temsilcisine aktar",
        )

    def _normalize(self, transcript: str | None) -> str:
        if not transcript:
            return ""
        lowered = (
            transcript.lower()
            .replace("ç", "c")
            .replace("ğ", "g")
            .replace("ı", "i")
            .replace("ö", "o")
            .replace("ş", "s")
            .replace("ü", "u")
        )
        return "".join(
            character
            for character in unicodedata.normalize("NFKD", lowered)
            if not unicodedata.combining(character)
        )
