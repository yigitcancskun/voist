import time

from src.services.live_session import DUPLICATE_TRANSCRIPT_WINDOW_S, LiveSessionService, _normalize_transcript_signature


def test_normalize_transcript_signature_collapses_spacing_and_punctuation():
    assert _normalize_transcript_signature("Selam, beni duyuyor musun?!") == "selam beni duyuyor musun"


def test_duplicate_final_is_suppressed_within_recent_window():
    service = LiveSessionService(container=None)
    session_id = "sim_test"
    service.last_final_transcript_signature[session_id] = "selam beni duyuyor musun"
    service.last_final_transcript_at[session_id] = time.monotonic()

    assert service._should_skip_duplicate_final(session_id, "Selam beni duyuyor musun?") is True


def test_duplicate_final_expires_after_window():
    service = LiveSessionService(container=None)
    session_id = "sim_test"
    service.last_final_transcript_signature[session_id] = "selam beni duyuyor musun"
    service.last_final_transcript_at[session_id] = time.monotonic() - (DUPLICATE_TRANSCRIPT_WINDOW_S + 0.1)

    assert service._should_skip_duplicate_final(session_id, "Selam beni duyuyor musun?") is False
