# Local development

## Prerequisites

- Python 3.9+
- `pip`

## Setup

```bash
git clone https://github.com/dikshant-exe/agent-software.git
cd agent-software
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # adjust as needed
python -m agentos init
python -m agentos seed      # demo data (prints demo API key)
python -m agentos run
```

## Running tests

```bash
python -m pytest tests/ -v
```

> Note: Tests were written but not executed in the build environment (Python was not installed on the build machine). Run them locally before deploying.

## Code style

No formatter is enforced. Keep code modular, typed where practical, and documented. Follow the existing module structure in `agentos/`.

## Adding a capability

1. Register it via the API (`POST /api/v1/capabilities`) or CLI seed.
2. Add a runner in `execution.py::_run_capability` for built-in capabilities.
3. Grant permissions to agents via policies.

## Environment variables

See `docs/ENV.md`.
