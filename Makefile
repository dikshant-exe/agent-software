.PHONY: install run test lint fmt clean docker-build docker-up docker-down

PY ?= python3

install:
	$(PY) -m pip install --upgrade pip
	$(PY) -m pip install -r requirements.txt

run:
	$(PY) -m agent_software.cli --registry data/registry.json --frontend frontend

run-auth:
	$(PY) -m agent_software.cli --registry data/registry.json --frontend frontend --api-key dev-key --rate-limit 120

test:
	$(PY) -m pytest tests/ -v

lint:
	$(PY) -m ruff check agent_software examples || true

fmt:
	$(PY) -m ruff format agent_software examples || true

clean:
	rm -rf .pytest_cache __pycache__ agent_software/__pycache__ examples/__pycache__ tests/__pycache__ data/*.json data/*.tmp build dist *.egg-info

docker-build:
	docker build -t agent-software .

docker-up:
	docker compose up -d

docker-down:
	docker compose down
