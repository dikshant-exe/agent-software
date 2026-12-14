"""Tests for workflow engine, permissions, and audit (pure logic)."""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agentos.workflows import WorkflowEngine, WorkflowError
from agentos.permissions import PolicyEngine, PermissionError
from agentos.security import constant_time_compare


def test_workflow_engine_instantiation():
    eng = WorkflowEngine("org-1")
    assert eng.organization_id == "org-1"


def test_topological_sort():
    steps = [
        {"id": "c", "depends_on": ["a", "b"]},
        {"id": "a", "depends_on": []},
        {"id": "b", "depends_on": ["a"]},
    ]
    ordered = WorkflowEngine._topological_sort(steps)
    ids = [s["id"] for s in ordered]
    assert ids.index("a") < ids.index("b")
    assert ids.index("b") < ids.index("c")


def test_circular_dependency():
    steps = [
        {"id": "a", "depends_on": ["b"]},
        {"id": "b", "depends_on": ["a"]},
    ]
    try:
        WorkflowEngine._topological_sort(steps)
        assert False, "Should have raised WorkflowError"
    except WorkflowError:
        pass


def test_policy_engine_instantiation():
    eng = PolicyEngine("org-1")
    assert eng.organization_id == "org-1"


def test_constant_time_compare():
    assert constant_time_compare("same", "same")
    assert not constant_time_compare("a", "b")
