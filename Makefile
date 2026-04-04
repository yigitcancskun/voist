API_DIR=apps/api
WEB_DIR=apps/web

.PHONY: db-up db-down db-logs api web test producer

db-up:
	docker compose up -d postgres

db-down:
	docker compose down

db-logs:
	docker compose logs -f postgres

api:
	cd $(API_DIR) && uv run uvicorn src.main:app --reload --host 0.0.0.0 --port 8000

web:
	pnpm --dir $(WEB_DIR) dev

test:
	cd $(API_DIR) && uv run pytest

producer:
	cd $(API_DIR) && uv run python ../../test_ws_producer.py
