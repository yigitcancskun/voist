from src.services.turkish_text import sanitize_voice_text


def test_sanitize_voice_text_removes_markdown_and_write_prompts():
    text = (
        "Lütfen sadece şunu yazın: **Kartınız sizde değilse:** "
        "\"Kartım çalındı\" yazın. İsterseniz önce \"başlat\" yazın."
    )

    sanitized = sanitize_voice_text(text)

    assert "**" not in sanitized
    assert " yazın" not in sanitized
    assert "söyleyin" in sanitized
    assert "\"başlat\" söyleyin" in sanitized


def test_sanitize_voice_text_removes_list_and_input_box_language():
    text = (
        "## Hızlı adımlar\n"
        "1. Kutuya son 4 haneyi girin.\n"
        "- Chat'e ad soyad yazın.\n"
        "- Mesaj olarak \"başlat\" yazın.\n"
        "- Tuşlayarak devam edin."
    )

    sanitized = sanitize_voice_text(text)

    assert "##" not in sanitized
    assert "1." not in sanitized
    assert "- " not in sanitized
    assert "kutuya" not in sanitized.lower()
    assert "chat'e" not in sanitized.lower()
    assert "yazın" not in sanitized.lower()
    assert "girin" not in sanitized.lower()
    assert "tuşla" not in sanitized.lower()
    assert '"başlat" söyleyin' in sanitized
    assert "söyleyin" in sanitized
