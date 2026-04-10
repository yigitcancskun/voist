# voist

Gercek zamanli RTC voice agent prototipi. Sistem akisi:
mikrofon -> STT -> LLM review -> TTS reply.

## Monorepo

- `apps/api`: FastAPI, WebSocket, SQLAlchemy, Qdrant, RTC orchestration
- `apps/web`: Next.js operator workspace (`/rtc`, `/review`, `/exports`)

## Docker ile calistirma

```bash
cp .env.example .env
docker compose up --build
```

UI: `http://localhost:3000`
API: `http://localhost:8000`
Health: `http://localhost:8000/health`

## Lokal gelistirme

### PostgreSQL

```bash
docker compose up -d postgres qdrant
```

Veritabani baglantisi:

```bash
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/voist
```

### Backend

```bash
cd apps/api
uv sync
export $(grep -v '^#' ../../.env | xargs)
uv run uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```

### Frontend

```bash
pnpm install
pnpm --filter web dev
```

## Temel akis

- `PostgreSQL` zorunludur. `DATABASE_URL` kullanilir.
- `/ws/live-session` canli RTC event akisidir.
- `/api/sessions` son oturumlar ve transcript gecmisi icin kullanilir.
- `Qdrant` retrieval ve turn indexing icin kullanilir.
- `/rtc` aktif test yuzeyidir.
- `/review` manuel karar duzeltme ve kalite inceleme ekranidir.
- `/exports` SFT ve DPO dataset ciktilari icin kullanilir.
