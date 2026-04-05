from __future__ import annotations

import re

REPLACEMENTS: tuple[tuple[str, str], ...] = (
    ("Türkce", "Türkçe"),
    ("Turkce", "Türkçe"),
    ("cagri", "çağrı"),
    ("Cagri", "Çağrı"),
    ("yanitin", "yanıtın"),
    ("yaniti", "yanıtı"),
    ("kisaligi", "kısalığı"),
    ("odagi", "odağı"),
    ("degerlendirildi", "değerlendirildi"),
    ("Kartinizi", "Kartınızı"),
    ("kartinizi", "kartınızı"),
    ("guvenceye", "güvenceye"),
    ("aldim", "aldım"),
    ("islemi", "işlemi"),
    ("Simdi", "Şimdi"),
    ("simdi", "şimdi"),
    ("hizli", "hızlı"),
    ("dogrulama", "doğrulama"),
    ("dogrulamasini", "doğrulamasını"),
    ("hizlica", "hızlıca"),
    ("edecegim", "edeceğim"),
    ("onceliklendiriyorum", "önceliklendiriyorum"),
    ("Gerekli", "Gerekli"),
    ("baslattim", "başlattım"),
    ("baslatiyorum", "başlatıyorum"),
    ("isleme", "işleme"),
    ("sekilde", "şekilde"),
    ("netlestirdim", "netleştirdim"),
    ("kisa", "kısa"),
    ("adimlarla", "adımlarla"),
    ("Islemi", "İşlemi"),
    ("baslatabilmem", "başlatabilmem"),
    ("icin", "için"),
    ("once", "önce"),
    ("detayli", "detaylı"),
    ("proseduru", "prosedürü"),
    ("aktaracagim", "aktaracağım"),
    ("Lutfen", "Lütfen"),
    ("tum", "tüm"),
    ("sirasiyla", "sırasıyla"),
    ("Canli", "Canlı"),
    ("aktarim", "aktarım"),
    ("baslatildi", "başlatıldı"),
    ("Kart", "Kart"),
    ("Talebinizi", "Talebinizi"),
)


def normalize_turkish_text(text: str) -> str:
    normalized = text
    for source, target in REPLACEMENTS:
        normalized = normalized.replace(source, target)
    return normalized


VOICE_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    ("**", ""),
    ("__", ""),
    ("`", ""),
    ("Lütfen sadece şunu yazın:", "Lütfen sadece şunu söyleyin:"),
    ("Lütfen sadece bunu yazın:", "Lütfen sadece bunu söyleyin:"),
    ("Lütfen şunu yazın:", "Lütfen şunu söyleyin:"),
    ("Lütfen bunu yazın:", "Lütfen bunu söyleyin:"),
    ("şunu yazın", "şunu söyleyin"),
    ("bunu yazın", "bunu söyleyin"),
    ("tek kelimeyle yazın", "tek kelimeyle söyleyin"),
    ("yazın.", "söyleyin."),
    ("yazın:", "söyleyin:"),
    (" yazın ", " söyleyin "),
    ("\"başlat\" yazın", "\"başlat\" deyin"),
    ("yazabilirsiniz", "söyleyebilirsiniz"),
    ("yazmanız", "söylemeniz"),
    ("yazarak", "söyleyerek"),
)

VOICE_REGEX_REPLACEMENTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\[([^\]]+)\]\([^)]+\)"), r"\1"),
    (re.compile(r"(?m)^\s*#{1,6}\s*"), ""),
    (re.compile(r"(?m)^\s*(?:[-*•]\s+|\d+[.)]\s+)"), ""),
    (re.compile(r"[*_`#]+"), ""),
    (
        re.compile(
            r"(?i)\b(?:chat'?e|sohbete|mesaja|kutuya|kutucuğa|alana|ekrana|buraya|aşağıya|yukarıya)\b\s+"
            r'([^.!?\n]{0,40}?)\s+\b(?:yaz(?:ın|iniz)|gir(?:in|iniz)|tuşla(?:yın|yınız)|söyleyin)\b'
        ),
        r"\1 söyleyin",
    ),
    (
        re.compile(r'(?i)"([^"]+)"\s+(?:yaz(?:ın|iniz)|gir(?:in|iniz)|tuşla(?:yın|yınız))'),
        r'"\1" söyleyin',
    ),
    (
        re.compile(r'(?i)\b(?:metin|mesaj)\s+olarak\s+([^.!?\n]{0,40}?)\s+\b(?:yaz(?:ın|iniz)|gir(?:in|iniz)|söyleyin)\b'),
        r"\1 söyleyin",
    ),
    (
        re.compile(r"(?i)\b(?:tuşla(?:yın|yınız)|tuşlayarak)\b"),
        "söyleyin",
    ),
)


def sanitize_voice_text(text: str) -> str:
    sanitized = normalize_turkish_text(text)
    for source, target in VOICE_REPLACEMENTS:
        sanitized = sanitized.replace(source, target)
    for pattern, replacement in VOICE_REGEX_REPLACEMENTS:
        sanitized = pattern.sub(replacement, sanitized)
    return " ".join(sanitized.split())
