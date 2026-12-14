"""Tests proving registry, schema validation, and gateway dispatch behave."""

from __future__ import annotations

import tempfile
import os

from agent_software import (
    Gateway,
    Registry,
    SchemaValidator,
    ValidationError,
    Tool,
)
from agent_software.store import JsonStore, tool_from_dict, tool_to_dict
from agent_software.models import Call, Result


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
    assert reg.unregister("echo") is False


def test_schema_validator_rejects_bad_input():
    schema = {
        "type": "object",
        "properties": {"city": {"type": "string"}, "temp_c": {"type": "number"}},
        "required": ["city", "temp_c"],
        "additionalProperties": False,
    }
    v = SchemaValidator(schema)
    v.validate({"city": "Berlin", "temp_c": 18.2})  # ok

    try:
        v.validate({"city": "Berlin"})  # missing required
        raise AssertionError("expected ValidationError")
    except ValidationError:
        pass

    try:
        v.validate({"city": "Berlin", "temp_c": "cold"})  # wrong type
        raise AssertionError("expected ValidationError")
    except ValidationError:
        pass

    try:
        v.validate({"city": "Berlin", "temp_c": 18.2, "extra": 1})  # additional props
        raise AssertionError("expected ValidationError")
    except ValidationError:
        pass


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

    no_handler = gw.call("echo", {"msg": "hi"})  # handler exists now, so ok
    assert no_handler.ok is True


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
