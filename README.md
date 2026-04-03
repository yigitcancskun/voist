# voist

Gercek zamanli Voice AI kalite kontrolu, telemetri ve DPO veri seti uretim boru hatti.

## Monorepo

- `apps/api`: FastAPI, WebSocket, SQLAlchemy, Pydantic, transformers
- `apps/web`: Next.js, TailwindCSS operator dashboard

## Gelistirme

### Backend

```bash
cd apps/api
uv sync
uv run uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```

### Frontend

```bash
pnpm install
pnpm --filter web dev
```

## Temel akis

- `POSTGRESQL` varsa `DATABASE_URL` kullanilir.
- Yerelde `SQLITE_DATABASE_URL` fallback olarak tanimlidir.
- `/ws/live-session` canli event akisidir.
- `/api/metrics/stats` toplu kalite metriklerini dondurur.
- `/api/dataset/export` onayli DPO kayitlarini JSONL olarak stream eder.

