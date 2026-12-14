// AgentOS TypeScript SDK
//
// Install: npm install agentos-sdk (or copy src into your project)
//
// Usage:
//   import { AgentOSClient } from "agentos-sdk";
//   const client = new AgentOSClient("http://127.0.0.1:8765", { apiKey: "agentos_live_..." });
//   const task = await client.createTask("echo", "ping", { message: "hi" });
//   const execution = await client.executeTask(task.id);
//   const receipt = await client.getReceipt(execution.id);

export class AgentOSError extends Error {
  readonly statusCode: number;
  readonly code: string;

  constructor(statusCode: number, code: string, message: string) {
    super(`${code}: ${message} (HTTP ${statusCode})`);
    this.name = "AgentOSError";
    this.statusCode = statusCode;
    this.code = code;
  }
}

export interface Capability {
  id: string;
  organization_id: string;
  name: string;
  slug: string;
  description: string;
  input_schema: any;
  output_schema: any;
  required_permissions: string[];
  execution_constraints: any;
  version: string;
  status: string;
  is_mcp: boolean;
  mcp_server_uri: string | null;
  error_definitions: any[];
  documentation_url: string | null;
  created_at: string;
  updated_at: string;
}

export interface Task {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  agent_id: string;
  capability_id: string | null;
  name: string;
  description: string;
  input_payload: any;
  status: "pending" | "approved" | "running" | "completed" | "failed" | "cancelled" | "rejected";
  priority: number;
  requires_approval: boolean;
  approved_by: string | null;
  approved_at: string | null;
  rejection_reason: string | null;
  timeout_seconds: number;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface Execution {
  id: string;
  task_id: string;
  organization_id: string;
  agent_id: string;
  capability_id: string | null;
  status: "running" | "completed" | "failed" | "cancelled" | "timed_out";
  input_payload: any;
  output_payload: any | null;
  error_code: string | null;
  error_message: string | null;
  started_at: string;
  completed_at: string | null;
  duration_ms: number | null;
  correlation_id: string;
  idempotency_key: string | null;
  retry_count: number;
  max_retries: number;
  resources_affected: string[];
  reversible: boolean;
  created_at: string;
  updated_at: string;
}

export interface ExecutionReceipt {
  receipt_id: string;
  receipt_hash: string;
  signature: string;
  algorithm: string;
  receipt_payload: any;
  verified: boolean;
}

export interface Approval {
  id: string;
  task_id: string;
  organization_id: string;
  requested_by_agent_id: string;
  requested_by_user_id: string | null;
  approver_user_id: string | null;
  status: "pending" | "approved" | "rejected" | "expired";
  reason: string | null;
  reviewer_comment: string | null;
  expires_at: string | null;
  decided_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface AuditEvent {
  id: string;
  organization_id: string;
  actor_type: string;
  actor_id: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  outcome: string;
  details: any;
  ip_address: string | null;
  user_agent: string | null;
  correlation_id: string | null;
  created_at: string;
}

export interface Health {
  status: string;
  service: string;
}

export interface AgentOSClientOptions {
  apiKey?: string;
  sessionCookie?: string;
  timeout?: number;
}

export class AgentOSClient {
  private baseUrl: string;
  private apiKey?: string;
  private sessionCookie?: string;
  private timeout: number;

  constructor(baseUrl: string, options: AgentOSClientOptions = {}) {
    this.baseUrl = baseUrl.replace(/\/+$/, "");
    this.apiKey = options.apiKey;
    this.sessionCookie = options.sessionCookie;
    this.timeout = options.timeout ?? 30;
  }

  private headers(extra: Record<string, string> = {}): HeadersInit {
    const h: Record<string, string> = {};
    if (this.apiKey) h["X-API-Key"] = this.apiKey;
    if (this.sessionCookie) h["Cookie"] = `agentos_session=${this.sessionCookie}`;
    return { ...h, ...extra };
  }

  private async request<T>(method: string, path: string, body?: any): Promise<T> {
    const url = `${this.baseUrl}/api/v1${path}`;
    const init: RequestInit = {
      method,
      headers: {
        ...this.headers(body ? { "Content-Type": "application/json" } : {}),
      },
    };
    if (body) init.body = JSON.stringify(body);

    const res = await fetch(url, init);
    const text = await res.text();
    let data: any = null;
    if (text) {
      try {
        data = JSON.parse(text);
      } catch {
        data = { message: text };
      }
    }

    if (!res.ok) {
      throw new AgentOSError(
        res.status,
        data?.error ?? "http_error",
        data?.message ?? text,
      );
    }
    return data as T;
  }

  // Capabilities
  async listCapabilities(params?: { status?: string; slug?: string; limit?: number; offset?: number }) {
    const qs = new URLSearchParams(params as Record<string, string>).toString();
    return this.request<{ capabilities: Capability[]; count: number }>(
      "GET",
      `/capabilities${qs ? `?${qs}` : ""}`,
    );
  }

  async getCapability(capabilityId: string) {
    return this.request<{ capability: Capability }>(`GET`, `/capabilities/${encodeURIComponent(capabilityId)}`);
  }

  // Tasks
  async listTasks(params?: { status?: string; agent_id?: string; limit?: number; offset?: number }) {
    const qs = new URLSearchParams(params as Record<string, string>).toString();
    return this.request<{ tasks: Task[]; count: number }>("GET", `/tasks${qs ? `?${qs}` : ""}`);
  }

  async createTask(capabilityId: string, name: string, inputPayload?: any, opts?: { workspaceId?: string; description?: string; priority?: number; requiresApproval?: boolean; timeoutSeconds?: number; idempotencyKey?: string }) {
    return this.request<{ task: Task }>("POST", "/tasks", {
      capability_id: capabilityId,
      name,
      input_payload: inputPayload ?? {},
      ...opts,
    });
  }

  async getTask(taskId: string) {
    return this.request<{ task: Task }>("GET", `/tasks/${encodeURIComponent(taskId)}`);
  }

  async executeTask(taskId: string, idempotencyKey?: string) {
    const headers: Record<string, string> = {};
    if (idempotencyKey) headers["X-Idempotency-Key"] = idempotencyKey;
    return this.request<{ execution: Execution }>("POST", `/tasks/${encodeURIComponent(taskId)}/execute`, undefined);
  }

  async cancelTask(taskId: string) {
    return this.request<{ ok: boolean }>("DELETE", `/tasks/${encodeURIComponent(taskId)}`);
  }

  // Executions
  async listExecutions(params?: { task_id?: string; status?: string; limit?: number; offset?: number }) {
    const qs = new URLSearchParams(params as Record<string, string>).toString();
    return this.request<{ executions: Execution[]; count: number }>("GET", `/executions${qs ? `?${qs}` : ""}`);
  }

  async getExecution(executionId: string) {
    return this.request<{ execution: Execution }>("GET", `/executions/${encodeURIComponent(executionId)}`);
  }

  // Receipts
  async getReceipt(receiptId: string) {
    return this.request<ExecutionReceipt>("GET", `/receipts/${encodeURIComponent(receiptId)}`);
  }

  // Approvals
  async listApprovals(params?: { status?: string; limit?: number; offset?: number }) {
    const qs = new URLSearchParams(params as Record<string, string>).toString();
    return this.request<{ approvals: Approval[]; count: number }>("GET", `/approvals${qs ? `?${qs}` : ""}`);
  }

  async decideApproval(approvalId: string, approved: boolean, comment?: string) {
    return this.request<{ task: Task }>("POST", `/approvals/${encodeURIComponent(approvalId)}/decide`, {
      approved,
      comment,
    });
  }

  // Audit
  async listAudit(params?: { actor_type?: string; action?: string; start_at?: string; end_at?: string; limit?: number; offset?: number }) {
    const qs = new URLSearchParams(params as Record<string, string>).toString();
    return this.request<{ events: AuditEvent[]; count: number }>("GET", `/audit${qs ? `?${qs}` : ""}`);
  }

  // Auth
  async login(email: string, password: string) {
    return this.request<{ token: string; user: any }>("POST", "/auth/login", { email, password });
  }

  async me() {
    return this.request<{ user: any }>("GET", "/auth/me");
  }

  async logout() {
    return this.request<{ ok: boolean }>("POST", "/auth/logout");
  }

  // Health
  async health() {
    return this.request<Health>("GET", "/health");
  }
}

export { AgentOSClient, AgentOSError };
export type { Capability, Task, Execution, ExecutionReceipt, Approval, AuditEvent, Health, AgentOSClientOptions };
