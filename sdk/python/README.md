# AgentOS Python SDK

Execution infrastructure for AI agents — Python client.

## Install

```bash
pip install -e sdk/python
# or copy sdk/python/agentos_sdk into your project
```

## Usage

```python
from agentos_sdk import AgentOSClient

client = AgentOSClient("http://127.0.0.1:8765", api_key="agentos_live_...")

# List capabilities
caps = client.list_capabilities()

# Create a task
task = client.create_task("echo", "ping", {"message": "hello"})

# Execute it
execution = client.execute_task(task["id"])

# Get the verifiable receipt
receipt = client.get_receipt(execution["id"])
print(receipt["verified"])  # True
```

## API

- `list_capabilities(**params)` — list capabilities
- `get_capability(capability_id)` — get one capability
- `list_tasks(**params)` — list tasks
- `create_task(capability_id, name, input_payload, **kwargs)` — create a task
- `get_task(task_id)` — get a task
- `execute_task(task_id, idempotency_key=None)` — execute a task
- `cancel_task(task_id)` — cancel a task
- `list_executions(**params)` — list executions
- `get_execution(execution_id)` — get an execution
- `get_receipt(receipt_id)` — verify a receipt
- `list_approvals(**params)` — list approvals
- `decide_approval(approval_id, approved, comment=None)` — approve/reject
- `list_audit(**params)` — list audit events
- `login(email, password)` — human login
- `me()` — current identity
- `logout()` — logout
- `health()` — health check

Raises `AgentOSError` with `status_code`, `code`, and `message` attributes on failure.
