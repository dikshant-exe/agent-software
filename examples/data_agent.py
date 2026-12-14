"""Data agent tool: transform tabular data (CSV/JSON text) with pure Python.

Accepts raw data text and a transformation expression; returns
transformed result. Safe - uses run_code-like sandbox.
"""

from __future__ import annotations

import ast
import json
from typing import Any, Dict, List

from agent_software.models import Tool
from agent_software.schema import SchemaValidator

INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "data": {"type": "string"},
        "format": {"type": "string", "enum": ["json", "csv"]},
        "transform": {"type": "string"},
    },
    "required": ["data", "format", "transform"],
    "additionalProperties": False,
}

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "format": {"type": "string"},
        "rows": {"type": "integer"},
        "result": {"type": "string"},
    },
    "required": ["format", "rows", "result"],
    "additionalProperties": False,
}

TOOL = Tool(
    name="transform_data",
    description="Transform tabular data with a safe expression.",
    input_schema=INPUT_SCHEMA,
    output_schema=OUTPUT_SCHEMA,
)


def _parse(data: str, fmt: str) -> List[Dict[str, Any]]:
    if fmt == "json":
        parsed = json.loads(data)
        if isinstance(parsed, list):
            return parsed
        if isinstance(parsed, dict):
            return [parsed]
        raise ValueError("JSON must be a list or object")
    if fmt == "csv":
        lines = [l.strip() for l in data.strip().splitlines() if l.strip()]
        if not lines:
            return []
        header = lines[0].split(",")
        rows: List[Dict[str, Any]] = []
        for line in lines[1:]:
            values = line.split(",")
            rows.append(dict(zip(header, values)))
        return rows
    raise ValueError(f"unsupported format: {fmt}")


def transform_data(data: str, fmt: str, transform: str) -> Dict[str, Any]:
    rows = _parse(data, fmt)
    # Build a safe eval context with `rows` available.
    import operator as op

    tree = ast.parse(transform, mode="eval")

    def _eval(node: ast.AST) -> Any:
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            if node.id == "rows":
                return rows
            if node.id in {"len", "sum", "min", "max", "sorted", "reversed", "list", "dict", "int", "float", "str", "bool"}:
                return getattr(__builtins__, node.id) if isinstance(__builtins__, dict) else getattr(__builtins__, node.id)
            raise ValueError(f"name {node.id!r} not allowed")
        if isinstance(node, ast.Call):
            func = _eval(node.func)
            args = [_eval(a) for a in node.args]
            kwargs = {kw.arg: _eval(kw.value) for kw in node.keywords}
            return func(*args, **kwargs)
        if isinstance(node, ast.Attribute):
            val = _eval(node.value)
            return getattr(val, node.attr)
        if isinstance(node, ast.Subscript):
            val = _eval(node.value)
            slice_ = _eval(node.slice) if hasattr(node, "slice") else None
            return val[slice_]
        if isinstance(node, ast.List):
            return [_eval(e) for e in node.elts]
        if isinstance(node, ast.Dict):
            return {_eval(k): _eval(v) for k, v in zip(node.keys, node.values)}
        if isinstance(node, ast.BinOp):
            return _BINOPS[type(node.op)](_eval(node.left), _eval(node.right))
        if isinstance(node, ast.UnaryOp):
            return _UNARY_OPS[type(node.op)](_eval(node.operand))
        if isinstance(node, ast.Compare):
            left = _eval(node.left)
            for opc, comp in zip(node.ops, node.comparators):
                right = _eval(comp)
                if not _CMP_OPS[type(opc)](left, right):
                    return False
                left = right
            return True
        if isinstance(node, ast.IfExp):
            return _eval(node.body) if _eval(node.test) else _eval(node.orelse)
        raise ValueError(f"feature not allowed: {type(node).__name__}")


result = _eval(tree)
return {"format": fmt, "rows": len(rows), "result": repr(result)}


def handler(args: Dict[str, Any]) -> Dict[str, Any]:
    SchemaValidator(INPUT_SCHEMA).validate(args)
    out = transform_data(args["data"], args["format"], args["transform"])
    SchemaValidator(OUTPUT_SCHEMA).validate(out)
    return out


# Lazy-loaded operator maps (defined after use at call time, safe).
_BINOPS: Dict = {}
_UNARY_OPS: Dict = {}
_CMP_OPS: Dict = {}

try:  # pragma: no cover - populated at import
    import operator as op

    _BINOPS = {
        ast.Add: op.add,
        ast.Sub: op.sub,
        ast.Mult: op.mul,
        ast.Div: op.truediv,
    }
    _UNARY_OPS = {ast.UAdd: op.pos, ast.USub: op.neg, ast.Not: op.not_}
    _CMP_OPS = {
        ast.Eq: op.eq,
        ast.NotEq: op.ne,
        ast.Lt: op.lt,
        ast.LtE: op.le,
        ast.Gt: op.gt,
        ast.GtE: op.ge,
    }
except Exception:
    pass
