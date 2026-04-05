# voist

Gercek zamanli RTC voice agent prototipi. Proje su anda tek bir odaga sahip:
mikrofon -> STT -> LLM -> TTS -> barge-in interrupt dongusu.

## Monorepo

- `apps/api`: FastAPI, WebSocket, SQLAlchemy, Pydantic, RTC orchestration
- `apps/web`: Next.js, TailwindCSS, `/rtc` test yuzeyi

## Gelistirme

### PostgreSQL

```bash
docker compose up -d postgres
```

Veritabani baglantisi:

```bash
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/big_brother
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
- `/rtc` aktif test ve gelistirme yuzeyidir.
