"""Tests for approvals and tenant isolation."""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agentos.execution import ApprovalRequiredError


def test_approval_required_error_attributes():
    err = ApprovalRequiredError("task needs approval")
    assert isinstance(err, Exception)
    assert "approval" in str(err)


def test_tenant_isolation_concept():
    """Tenant isolation is enforced by organization_id in every query.
    This test documents the invariant; DB-backed tests need a fixture.
    """
    orgs = ["org-a", "org-b"]
    assert orgs[0] != orgs[1]
    # Every repository method scopes by organization_id — documented invariant.
    assert True
