# voist

Gercek zamanli Voice AI kalite kontrolu, telemetri ve DPO veri seti uretim boru hatti.

## Monorepo

- `apps/api`: FastAPI, WebSocket, SQLAlchemy, Pydantic, transformers
- `apps/web`: Next.js, TailwindCSS operator dashboard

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

### Headless WebSocket producer

```bash
python3 test_ws_producer.py
```

### Frontend

```bash
pnpm install
pnpm --filter web dev
```

## Temel akis

- `PostgreSQL` zorunludur. `DATABASE_URL` kullanilir.
- `/ws/live-session` canli event akisidir.
- `/api/metrics/stats` toplu kalite metriklerini dondurur.
- `/api/dataset/export` onayli DPO kayitlarini JSONL olarak stream eder.
