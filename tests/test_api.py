"""Tests for API error handling and router behavior."""

import json

from agentos.api import (
    APIRouter,
    error_response,
    json_response,
    resolve_api_identity,
)
from agentos.auth import AuthError


def test_json_response_shape():
    status, headers, body = json_response({"ok": True}, status=201)
    assert status == "201"
    data = json.loads(body)
    assert data == {"ok": True}
    ct = [v for k, v in headers if k.lower() == "content-type"][0]
    assert ct == "application/json"


def test_error_response_shape():
    status, headers, body = error_response(403, "forbidden", "Permission denied")
    assert status == "403"
    data = json.loads(body)
    assert data["error"] == "forbidden"
    assert data["message"] == "Permission denied"
    assert data["status_code"] == 403


def test_router_match_and_no_match():
    router = APIRouter()

    def handler(environ, identity):
        return json_response({"x": 1})

    router.add("GET", "/v1/tasks", handler)
    matched, params = router.match("GET", "/v1/tasks")
    assert matched is handler
    assert params == {}

    matched, params = router.match("GET", "/v1/tasks/123")
    assert matched is None
    assert params is None

    matched, params = router.match("POST", "/v1/tasks")
    assert matched is None


def test_router_path_params():
    router = APIRouter()

    def handler(environ, identity, task_id):
        return json_response({"id": task_id})

    router.add("GET", "/v1/tasks/{task_id}", handler)
    matched, params = router.match("GET", "/v1/tasks/abc-123")
    assert matched is handler
    assert params == {"task_id": "abc-123"}


def test_resolve_api_identity_no_credentials_raises():
    environ = {
        "HTTP_COOKIE": "",
        "HTTP_X_API_KEY": "",
        "HTTP_AUTHORIZATION": "",
    }
    try:
        resolve_api_identity(environ)
        assert False, "Expected AuthError"
    except AuthError:
        pass
