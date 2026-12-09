# DUO - common developer commands.
# Python dependencies are managed by uv (single root .venv).
# Frontend dependencies are managed by npm.

UV ?= uv
NPM ?= npm
NODE_DIR ?=

# On Windows without npm on PATH, run e.g.:
#   make NODE_DIR="D:\tools\node-v26.14.0-win-x64" test-frontend
ifneq ($(NODE_DIR),)
NPM := $(NODE_DIR)/npm.cmd
endif

.PHONY: help install migrate seed reset-demo test test-backend test-frontend lint format typecheck dev-backend dev-frontend clean

help:
	@echo "DUO make targets:"
	@echo "  install         Install backend (uv) and frontend (npm) dependencies"
	@echo "  migrate         Apply database migrations"
	@echo "  seed            Seed demo data (if empty)"
	@echo "  reset-demo      Wipe and regenerate synthetic demo data"
	@echo "  test            Run backend + frontend test suites"
	@echo "  test-backend    Run backend tests"
	@echo "  test-frontend   Run frontend tests"
	@echo "  lint            Run ruff + eslint"
	@echo "  format          Run ruff --fix + prettier"
	@echo "  typecheck       Run mypy + tsc"
	@echo "  dev-backend     Start FastAPI on :8000"
	@echo "  dev-frontend    Start Vite on :5173"

install:
	$(UV) sync
	cd frontend && $(NPM) install

migrate:
	$(UV) run alembic -c backend/alembic.ini upgrade head

seed:
	$(UV) run python -m scripts.seed

reset-demo:
	$(UV) run python -m scripts.seed --reset

test: test-backend test-frontend

test-backend:
	$(UV) run pytest

test-frontend:
	cd frontend && $(NPM) run test

lint:
	$(UV) run ruff check .
	cd frontend && $(NPM) run lint

format:
	$(UV) run ruff check --fix .
	cd frontend && $(NPM) run format

typecheck:
	$(UV) run mypy
	cd frontend && $(NPM) run typecheck

dev-backend:
	$(UV) run uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload

dev-frontend:
	cd frontend && $(NPM) run dev

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache frontend/coverage frontend/dist
	find . -name "__pycache__" -type d -prune -exec rm -rf {} +
