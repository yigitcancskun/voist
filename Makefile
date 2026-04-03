API_DIR=apps/api
WEB_DIR=apps/web

.PHONY: api web test

api:
	cd $(API_DIR) && uv run uvicorn src.main:app --reload --host 0.0.0.0 --port 8000

web:
	pnpm --dir $(WEB_DIR) dev

test:
	cd $(API_DIR) && uv run pytest

