# Memory

## Working agreement

- After each meaningful implementation change, update `progress.md`.
- Keep a persistent running note here in `memory.md` for process-level agreements and reminders.

## Current reminders

- The user wants every completed change recorded after the work is done.
- Prefer saving implementation history to `progress.md`.
- Use `memory.md` for durable collaboration notes like this one.
- When debugging RTC, do not trust missing app logs by themselves; the backend logger may not surface `info` lines consistently. Prefer structural fixes and error-path logging that survives live sessions.
- Silero VAD can throw on too-short chunks; guard short frames and fall back instead of letting model exceptions poison the RTC ingest loop.
- For browser TTS playback, always ensure `AudioContext` is created from a user gesture; otherwise HTMLAudio autoplay failures leave no real decode fallback.
- When audio is missing, log the TTS payload path explicitly: provider, content type, byte length, and chosen delivery mode.
- Guard browser stop-capture teardown so it only closes RTC sessions when an actual peer/media capture exists; otherwise preflight cleanup can produce misleading `DELETE` traffic.
- When starting a brand-new RTC session, shut down the previous live capture before assigning the new session id; do not hide teardown inside `startMicrophoneCapture()`.
