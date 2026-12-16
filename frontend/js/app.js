/* AgentOS Frontend Application — vanilla JS, no build step */

const API_BASE = "/api/v1";
const CSRF_TOKEN_NAME = "X-CSRF-Token";

class AgentOSAPI {
  constructor(baseUrl = API_BASE) {
    this.baseUrl = baseUrl;
  }

  async request(path, options = {}) {
    const headers = {
      "Content-Type": "application/json",
      ...options.headers,
    };
    const token = this.getToken();
    if (token) headers["X-API-Key"] = token;

    const res = await fetch(`${this.baseUrl}${path}`, {
      ...options,
      headers,
    });

    const contentType = res.headers.get("content-type") || "";
    let data;
    if (contentType.includes("application/json")) {
      data = await res.json();
    } else {
      data = { message: await res.text() };
    }

    if (!res.ok) {
      const err = new Error(data.message || `Request failed: ${res.status}`);
      err.status = res.status;
      err.code = data.error;
      err.data = data;
      throw err;
    }
    return data;
  }

  getToken() {
    if (typeof localStorage !== "undefined") {
      return localStorage.getItem("agentos_token");
    }
    return null;
  }

  setToken(token) {
    if (typeof localStorage !== "undefined") {
      localStorage.setItem("agentos_token", token);
    }
  }

  clearToken() {
    if (typeof localStorage !== "undefined") {
      localStorage.removeItem("agentos_token");
    }
  }

  // Capabilities
  async listCapabilities() {
    return this.request("/capabilities");
  }
  async getCapability(id) {
    return this.request(`/capabilities/${encodeURIComponent(id)}`);
  }

  // Tasks
  async listTasks() {
    return this.request("/tasks");
  }
  async createTask(payload) {
    return this.request("/tasks", { method: "POST", body: JSON.stringify(payload) });
  }
  async getTask(id) {
    return this.request(`/tasks/${encodeURIComponent(id)}`);
  }
  async executeTask(id, idempotencyKey) {
    const headers = idempotencyKey ? { "X-Idempotency-Key": idempotencyKey } : {};
    return this.request(`/tasks/${encodeURIComponent(id)}/execute`, { method: "POST", headers });
  }
  async cancelTask(id) {
    return this.request(`/tasks/${encodeURIComponent(id)}`, { method: "DELETE" });
  }

  // Executions
  async listExecutions() {
    return this.request("/executions");
  }
  async getExecution(id) {
    return this.request(`/executions/${encodeURIComponent(id)}`);
  }

  // Receipts
  async getReceipt(id) {
    return this.request(`/receipts/${encodeURIComponent(id)}`);
  }

  // Approvals
  async listApprovals() {
    return this.request("/approvals");
  }
  async decideApproval(id, approved, comment) {
    return this.request(`/approvals/${encodeURIComponent(id)}/decide`, {
      method: "POST",
      body: JSON.stringify({ approved, comment }),
    });
  }

  // Audit
  async listAudit() {
    return this.request("/audit");
  }
}

window.AgentOSAPI = AgentOSAPI;

// Simple DOM helpers
window.$ = (sel, root = document) => root.querySelector(sel);
window.$$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
window.escapeHtml = (str) => {
  const div = document.createElement("div");
  div.textContent = str;
  return div.innerHTML;
};

window.formatDate = (iso) => {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString();
  } catch { return iso; }
};

window.renderBadge = (status) => {
  const map = {
    active: "bg-active",
    pending: "bg-pending",
    completed: "bg-active",
    failed: "bg-failed",
    running: "bg-running",
    cancelled: "bg-cancelled",
    rejected: "bg-rejected",
    approved: "bg-approved",
  };
  const cls = map[status] || "";
  return `<span class="badge ${cls}">${escapeHtml(status)}</span>`;
};
