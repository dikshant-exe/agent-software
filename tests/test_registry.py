"""Tests for registry, schema validation, gateway dispatch, composition, memory."""

from __future__ import annotations

import json
import os
import tempfile

import pytest

from agent_software import Gateway, Registry, SchemaValidator, ValidationError, Tool
from agent_software.agent import Agent
from agent_software.composition import Chain, Pipeline, PipelineStep
from agent_software.memory import Memory
from agent_software.metrics import Metrics
from agent_software.models import Call, Result
from agent_software.store import JsonStore, tool_from_dict, tool_to_dict


# ---------------------------------------------------------------------------
# registry
# ---------------------------------------------------------------------------

def test_registry_register_and_get():
    reg = Registry()
    tool = Tool(
        name="echo",
        description="Echoes input.",
        input_schema={"type": "object", "properties": {"msg": {"type": "string"}}, "required": ["msg"]},
        output_schema={"type": "object", "properties": {"msg": {"type": "string"}}, "required": ["msg"]},
    )
    reg.register(tool)
    assert reg.get("echo") is tool
    assert reg.contains("echo")
    assert reg.names() == ["echo"]
    assert len(reg) == 1
    assert reg.unregister("echo") is True
    assert reg.get("echo") is None


def test_schema_validator_rejects_bad_input():
    schema = {
        "type": "object",
        "properties": {"city": {"type": "string"}, "temp_c": {"type": "number"}},
        "required": ["city", "temp_c"],
        "additionalProperties": False,
    }
    v = SchemaValidator(schema)
    v.validate({"city": "Berlin", "temp_c": 18.2})

    with pytest.raises(ValidationError):
        v.validate({"city": "Berlin"})

    with pytest.raises(ValidationError):
        v.validate({"city": "Berlin", "temp_c": "cold"})

    with pytest.raises(ValidationError):
        v.validate({"city": "Berlin", "temp_c": 18.2, "extra": 1})


def test_gateway_rejects_unknown_tool():
    reg = Registry()
    gw = Gateway(reg)
    result = gw.call("nope", {})
    assert result.ok is False
    assert result.error_code == "tool_not_found"


def test_gateway_validates_and_dispatches():
    reg = Registry()
    gw = Gateway(reg)

    def echo_handler(args):
        return {"msg": args["msg"]}

    tool = Tool(
        name="echo",
        description="echo",
        input_schema={"type": "object", "properties": {"msg": {"type": "string"}}, "required": ["msg"]},
        output_schema={"type": "object", "properties": {"msg": {"type": "string"}}, "required": ["msg"]},
    )
    reg.register(tool)
    gw.register_handler("echo", echo_handler)

    result = gw.call("echo", {"msg": "hi"})
    assert result.ok is True
    assert result.data == {"msg": "hi"}

    bad = gw.call("echo", {"msg": 5})
    assert bad.ok is False
    assert bad.error_code == "invalid_input"


def test_call_dispatch_dataclass():
    reg = Registry()
    gw = Gateway(reg)

    def handler(args):
        return {"ok": True}

    tool = Tool(
        name="p",
        description="p",
        input_schema={"type": "object", "properties": {}, "required": []},
        output_schema={"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]},
    )
    reg.register(tool)
    gw.register_handler("p", handler)

    result = gw.dispatch(Call(tool="p", args={}))
    assert result.ok is True
    assert result.data == {"ok": True}


def test_json_store_roundtrip():
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "registry.json")
        store = JsonStore(path)

        tool = Tool(
            name="t",
            description="d",
            input_schema={"type": "object"},
            output_schema={"type": "object"},
        )
        store.save([tool_to_dict(tool)])

        loaded = store.load()
        assert len(loaded) == 1
        assert tool_from_dict(loaded[0]) == tool


# ---------------------------------------------------------------------------
# memory
# ---------------------------------------------------------------------------

def test_memory_add_recent_facts():
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "mem.json")
        mem = Memory(path)
        mem.add("tool_call", {"tool": "calc", "ok": True})
        mem.set_fact("city", "Berlin")
        assert mem.get_fact("city") == "Berlin"
        assert len(mem.recent(5)) == 1
        assert mem.facts()["city"] == "Berlin"
        mem.clear()
        assert mem.recent(5) == []


# ---------------------------------------------------------------------------
# metrics
# ---------------------------------------------------------------------------

def test_metrics_record_and_snapshot():
    m = Metrics()
    m.record("calc", True, 0.01)
    m.record("calc", False, 0.02)
    m.record("fetch", True, 0.05)
    snap = m.snapshot()
    assert snap["total_calls"] == 3
    assert snap["total_errors"] == 1
    assert snap["tools"]["calc"]["calls"] == 2
    assert snap["tools"]["calc"]["errors"] == 1
    prom = m.prometheus()
    assert 'tool_calls{tool="calc"} 2' in prom


# ---------------------------------------------------------------------------
# composition
# ---------------------------------------------------------------------------

def test_pipeline_stops_on_first_failure():
    reg = Registry()
    gw = Gateway(reg)

    def fail_handler(args):
        raise ValueError("boom")

    def ok_handler(args):
        return {"x": 1}

    t1 = Tool(
        name="t1",
        description="t1",
        input_schema={"type": "object"},
        output_schema={"type": "object"},
    )
    t2 = Tool(
        name="t2",
        description="t2",
        input_schema={"type": "object"},
        output_schema={"type": "object"},
    )
    reg.register(t1)
    reg.register(t2)
    gw.register_handler("t1", ok_handler)
    gw.register_handler("t2", fail_handler)

    pipe = Pipeline(
        gw,
        [
            PipelineStep(tool="t1", args={}, output_key="a"),
            PipelineStep(tool="t2", args={}),
        ],
    )
    result = pipe.run()
    assert result.ok is False
    assert result.error_code == "handler_error"


def test_chain_collects_all_results():
    reg = Registry()
    gw = Gateway(reg)

    def ok_handler(args):
        return {"ok": True}

    t = Tool(
        name="t",
        description="t",
        input_schema={"type": "object"},
        output_schema={"type": "object"},
    )
    reg.register(t)
    gw.register_handler("t", ok_handler)

    chain = Chain(gw, [{"tool": "t", "args": {}, "key": "a"}, {"tool": "t", "args": {}, "key": "b"}])
    out = chain.run()
    assert out["ok"] is True
    assert out["outputs"]["a"]["ok"] is True
    assert out["outputs"]["b"]["ok"] is True


# ---------------------------------------------------------------------------
# agent base
# ---------------------------------------------------------------------------

def test_agent_call_structure():
    # Agent needs a live gateway; we only construct it here to confirm importability.
    a = Agent("test-agent", "http://127.0.0.1:8765")
    assert a.name == "test-agent"
    assert a.history == []
