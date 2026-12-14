# Workflow guide

## Definition format

```json
{
  "steps": [
    {
      "id": "step-1",
      "capability_id": "echo",
      "name": "Fetch data",
      "input_payload": { "message": "hello" },
      "depends_on": [],
      "requires_approval": false,
      "timeout_seconds": 300
    },
    {
      "id": "step-2",
      "capability_id": "calculate",
      "name": "Compute result",
      "input_payload": { "expression": "2 + 2" },
      "depends_on": ["step-1"],
      "requires_approval": true,
      "timeout_seconds": 300
    }
  ]
}
```

## Step fields

| Field | Description |
|-------|-------------|
| `id` | Unique step identifier |
| `capability_id` | Capability to invoke |
| `name` | Human-readable step name |
| `input_payload` | Input for the capability |
| `depends_on` | Step IDs that must complete first |
| `condition` | Optional conditional expression |
| `requires_approval` | Require human approval before this step |
| `timeout_seconds` | Step timeout |

## Execution

Workflows are executed step-by-step in topological order. Each step creates a task and executes it. Failures are isolated — one failed step does not stop others (configurable). Steps requiring approval create pending approval records.

## No distributed transactions

AgentOS does not claim distributed transaction guarantees. If a later step fails after earlier steps succeeded, earlier effects are not automatically rolled back. Use compensation logic in your capability handlers where needed.
