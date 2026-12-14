# Permissions guide

## Model

AgentOS uses a hybrid **RBAC + ABAC** policy engine:

- **RBAC:** Permissions are assigned to subjects (agents/users) via policies.
- **ABAC:** Policies can carry conditions (JSON) evaluated against the request context (actor type, org, workspace, resource type, resource ID).

## Permission structure

Each permission has:
- `resource_type` — capability, task, workflow, approval, receipt, or `*`
- `action` — read, write, execute, approve, revoke, manage, or `manage`
- `conditions` — JSON ABAC conditions

Each policy maps a subject (agent/user ID) to a permission with an effect (`allow` or `deny`) and optional expiry.

## Deny-override

Deny policies are evaluated first. Any matching deny wins over allows.

## Enforcement

Authorization is enforced server-side in:
- `execution.py` — task creation, execution, cancellation.
- `workflows.py` — workflow creation, activation, execution.
- `capabilities.py` — capability execution permission check.
- API routes — every endpoint calls `require_permission`.

## Example policy

Allow agent `agent-1` to execute capability `cap-1`:

```json
{
  "subject_type": "agent",
  "subject_id": "agent-1",
  "permission_id": "perm-execute-echo",
  "effect": "allow"
}
```

Where `perm-execute-echo` maps to action `execute` on resource_type `capability`.

## Least privilege

Agents start with no permissions. Grant only the capabilities each agent needs. Review `docs/SECURITY.md` for the threat model.
