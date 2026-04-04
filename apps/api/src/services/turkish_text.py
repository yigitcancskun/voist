from __future__ import annotations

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
