.PHONY: init migrate seed run test lint install docker-build docker-up docker-down clean

PY ?= python3

install:
	$(PY) -m pip install --upgrade pip
	$(PY) -m pip install -r requirements.txt

init:
	$(PY) -m agentos init

migrate:
	$(PY) -m agentos migrate

seed:
	$(PY) -m agentos seed

run:
	$(PY) -m agentos run --host 127.0.0.1 --port 8765

test:
	$(PY) -m pytest tests/ -v

lint:
	$(PY) -m ruff check agentos tests frontend || true

clean:
	rm -rf .pytest_cache __pycache__ agentos/__pycache__ tests/__pycache__ data/*.db data/*.db-wal data/*.db-shm build dist *.egg-info .venv

docker-build:
	docker build -t agentos .

docker-up:
	docker compose up -d

docker-down:
	docker compose down
