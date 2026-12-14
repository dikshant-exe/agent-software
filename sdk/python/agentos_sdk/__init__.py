"""AgentOS Python SDK.

Install:
    pip install agentos-sdk

Usage:
    from agentos_sdk import AgentOSClient

    client = AgentOSClient("http://127.0.0.1:8765", api_key="agentos_live_...")
    task = client.create_task("echo", "ping", {"message": "hi"})
    execution = client.execute_task(task["id"])
    receipt = client.get_receipt(execution["id"])
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Dict, Optional


class AgentOSError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        self.status_code = status_code
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message} (HTTP {status_code})")


class AgentOSClient:
    def __init__(self, base_url: str, api_key: Optional[str] = None, timeout: int = 30):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self._session_cookie: Optional[str] = None

    def _headers(self, extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        headers: Dict[str, str] = {}
        if self.api_key:
            headers["X-API-Key"] = self.api_key
        if self._session_cookie:
            headers["Cookie"] = f"agentos_session={self._session_cookie}"
        if extra:
            headers.update(extra)
        return headers

    def _request(self, method: str, path: str, body: Optional[Dict[str, Any]] = None) -> Any:
        url = f"{self.base_url}/api/v1{path}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(
            url,
            data=data,
            method=method,
            headers={**self._headers({"Content-Type": "application/json"} if data else {})},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                payload = json.loads(raw)
            except Exception:
                payload = {"error": "http_error", "message": raw, "status_code": exc.code}
            raise AgentOSError(
                status_code=exc.code,
                code=payload.get("error", "http_error"),
                message=payload.get("message", raw),
            ) from exc

    # ----- Capabilities -----
    def list_capabilities(self, **params) -> Dict[str, Any]:
        qs = "&".join(f"{k}={v}" for k, v in params.items()) if params else ""
        return self._request("GET", f"/capabilities?{qs}" if qs else "/capabilities")

    def get_capability(self, capability_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/capabilities/{capability_id}")

    # ----- Tasks -----
    def list_tasks(self, **params) -> Dict[str, Any]:
        qs = "&".join(f"{k}={v}" for k, v in params.items()) if params else ""
        return self._request("GET", f"/tasks?{qs}" if qs else "/tasks")

    def create_task(
        self,
        capability_id: str,
        name: str,
        input_payload: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        body: Dict[str, Any] = {
            "capability_id": capability_id,
            "name": name,
            "input_payload": input_payload or {},
            **kwargs,
        }
        return self._request("POST", "/tasks", body)

    def get_task(self, task_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/tasks/{task_id}")

    def execute_task(self, task_id: str, idempotency_key: Optional[str] = None) -> Dict[str, Any]:
        headers: Dict[str, str] = {}
        if idempotency_key:
            headers["X-Idempotency-Key"] = idempotency_key
        return self._request("POST", f"/tasks/{task_id}/execute")

    def cancel_task(self, task_id: str) -> Dict[str, Any]:
        return self._request("DELETE", f"/tasks/{task_id}")

    # ----- Executions -----
    def list_executions(self, **params) -> Dict[str, Any]:
        qs = "&".join(f"{k}={v}" for k, v in params.items()) if params else ""
        return self._request("GET", f"/executions?{qs}" if qs else "/executions")

    def get_execution(self, execution_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/executions/{execution_id}")

    # ----- Receipts -----
    def get_receipt(self, receipt_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/receipts/{receipt_id}")

    # ----- Approvals -----
    def list_approvals(self, **params) -> Dict[str, Any]:
        qs = "&".join(f"{k}={v}" for k, v in params.items()) if params else ""
        return self._request("GET", f"/approvals?{qs}" if qs else "/approvals")

    def decide_approval(self, approval_id: str, approved: bool, comment: Optional[str] = None) -> Dict[str, Any]:
        return self._request(
            "POST",
            f"/approvals/{approval_id}/decide",
            {"approved": approved, "comment": comment},
        )

    # ----- Audit -----
    def list_audit(self, **params) -> Dict[str, Any]:
        qs = "&".join(f"{k}={v}" for k, v in params.items()) if params else ""
        return self._request("GET", f"/audit?{qs}" if qs else "/audit")

    # ----- Auth -----
    def login(self, email: str, password: str) -> Dict[str, Any]:
        result = self._request("POST", "/auth/login", {"email": email, "password": password})
        # Extract session cookie from response would need opener; simplified here.
        return result

    def me(self) -> Dict[str, Any]:
        return self._request("GET", "/auth/me")

    def logout(self) -> Dict[str, Any]:
        return self._request("POST", "/auth/logout")

    # ----- Health -----
    def health(self) -> Dict[str, Any]:
        return self._request("GET", "/health")
