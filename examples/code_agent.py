"""Code agent tool: run Python expressions in a restricted sandbox.

Only pure expressions are allowed (no statements, no imports, no
attribute access to dunder methods, no open/exec/eval). Returns the
repr of the result. Safe enough for agent arithmetic/data transform.
"""

from __future__ import annotations

import ast
from typing import Any, Dict

from agent_software.models import Tool
from agent_software.schema import SchemaValidator

INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "expression": {"type": "string"},
    },
    "required": ["expression"],
    "additionalProperties": False,
}

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "expression": {"type": "string"},
        "result": {"type": "string"},
    },
    "required": ["expression", "result"],
    "additionalProperties": False,
}

TOOL = Tool(
    name="run_code",
    description="Evaluate a pure Python expression in a sandbox.",
    input_schema=INPUT_SCHEMA,
    output_schema=OUTPUT_SCHEMA,
)

_BLACKLIST_ATTRS = {
    "__import__", "__builtins__", "__class__", "__globals__", "__code__",
    "__subclasses__", "__mro__", "__getattribute__",
}


def _safe_eval(node: ast.AST) -> Any:
    if isinstance(node, ast.Expression):
        return _safe_eval(node.body)
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Tuple):
        return tuple(_safe_eval(e) for e in node.elts)
    if isinstance(node, ast.List):
        return [_safe_eval(e) for e in node.elts]
    if isinstance(node, ast.Dict):
        return {_safe_eval(k): _safe_eval(v) for k, v in zip(node.keys, node.values)}
    if isinstance(node, ast.BinOp):
        return _BINOPS[type(node.op)](_safe_eval(node.left), _safe_eval(node.right))
    if isinstance(node, ast.UnaryOp):
        return _UNARY_OPS[type(node.op)](_safe_eval(node.operand))
    if isinstance(node, ast.Compare):
        left = _safe_eval(node.left)
        for op, comparator in zip(node.ops, node.comparators):
            right = _safe_eval(comparator)
            if not _CMP_OPS[type(op)](left, right):
                return False
            left = right
        return True
    if isinstance(node, ast.BoolOp):
        values = [_safe_eval(v) for v in node.values]
        if isinstance(node.op, ast.And):
            return all(values)
        return any(values)
    if isinstance(node, ast.Name):
        if node.id in _SAFE_NAMES:
            return _SAFE_NAMES[node.id]
        raise ValueError(f"name {node.id!r} not allowed")
    raise ValueError(f"expression feature not allowed: {type(node).__name__}")


import operator as op  # noqa: E402

_BINOPS = {
    ast.Add: op.add,
    ast.Sub: op.sub,
    ast.Mult: op.mul,
    ast.Div: op.truediv,
    ast.FloorDiv: op.floordiv,
    ast.Mod: op.mod,
    ast.Pow: op.pow,
    ast.LShift: op.lshift,
    ast.RShift: op.rshift,
    ast.BitOr: op.or_,
    ast.BitAnd: op.and_,
    ast.BitXor: op.xor,
    ast.Invert: op.invert,
}
_UNARY_OPS = {
    ast.UAdd: op.pos,
    ast.USub: op.neg,
    ast.Not: op.not_,
}
_CMP_OPS = {
    ast.Eq: op.eq,
    ast.NotEq: op.ne,
    ast.Lt: op.lt,
    ast.LtE: op.le,
    ast.Gt: op.gt,
    ast.GtE: op.ge,
    ast.Is: op.is_,
    ast.IsNot: op.is_not,
    ast.In: lambda a, b: a in b,
    ast.NotIn: lambda a, b: a not in b,
}
_SAFE_NAMES = {
    "True": True,
    "False": False,
    "None": None,
    "abs": abs,
    "min": min,
    "max": max,
    "sum": sum,
    "round": round,
    "len": len,
    "sorted": sorted,
    "reversed": reversed,
    "enumerate": enumerate,
    "zip": zip,
    "range": range,
    "int": int,
    "float": float,
    "str": str,
    "bool": bool,
    "list": list,
    "dict": dict,
    "tuple": tuple,
    "set": set,
}


def run_code(expression: str) -> Dict[str, Any]:
    tree = ast.parse(expression, mode="eval")
    result = _safe_eval(tree)
    return {"expression": expression, "result": repr(result)}


def handler(args: Dict[str, Any]) -> Dict[str, Any]:
    SchemaValidator(INPUT_SCHEMA).validate(args)
    result = run_code(args["expression"])
    SchemaValidator(OUTPUT_SCHEMA).validate(result)
    return result
