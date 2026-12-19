.PHONY: up down migrate revision check test-unit test-integration test-security eval chaos lint type format

PYTHON ?= python3
COMPOSE ?= docker compose

up:
	$(COMPOSE) up -d postgres redis ollama

down:
	$(COMPOSE) down

migrate:
	$(PYTHON) -m alembic upgrade head

revision:
	@if [ -z "$(msg)" ]; then echo "Usage: make revision msg='add table'"; exit 1; fi
	$(PYTHON) -m alembic revision -m "$(msg)"

lint:
	$(PYTHON) -m ruff check .

format:
	$(PYTHON) -m ruff format .

type:
	$(PYTHON) -m mypy

test-unit:
	$(PYTHON) -m pytest tests/unit -q

test-integration:
	$(PYTHON) -m pytest tests/integration -q

test-security:
	$(PYTHON) -m pytest tests/security -q

check: lint type test-unit test-integration test-security

eval:
	$(PYTHON) evals/run.py

chaos:
	$(PYTHON) -m pytest tests/chaos -q
