"""Calculator agent tool: safe arithmetic for agents.

Exposes a typed contract so agents can compute without guessing.
Only basic arithmetic (+, -, *, /, **, parentheses) and numeric
literals are allowed — no name lookups, no function calls, no imports.
"""

from __future__ import annotations

import ast
import operator as op
from typing import Any, Dict

from agent_software.models import Tool
from agent_software.schema import SchemaValidator

INPUT_SCHEMA = {
    "type": "object",
    "properties": {"expression": {"type": "string"}},
    "required": ["expression"],
    "additionalProperties": False,
}

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "expression": {"type": "string"},
        "result": {"type": "number"},
    },
    "required": ["expression", "result"],
    "additionalProperties": False,
}

TOOL = Tool(
    name="calculate",
    description="Evaluate a safe arithmetic expression.",
    input_schema=INPUT_SCHEMA,
    output_schema=OUTPUT_SCHEMA,
)

# Allowed binary / unary operators.
_BINOPS = {
    ast.Add: op.add,
    ast.Sub: op.sub,
    ast.Mult: op.mul,
    ast.Div: op.truediv,
    ast.Pow: op.pow,
    ast.Mod: op.mod,
}
_UNARYOPS = {
    ast.UAdd: op.pos,
    ast.USub: op.neg,
}


def _eval(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)):
            return float(node.value)
        raise ValueError("Only numeric literals are allowed")
    if isinstance(node, ast.BinOp):
        left = _eval(node.left)
        right = _eval(node.right)
        fn = _BINOPS.get(type(node.op))
        if fn is None:
            raise ValueError("Unsupported operator")
        return fn(left, right)
    if isinstance(node, ast.UnaryOp):
        operand = _eval(node.operand)
        fn = _UNARYOPS.get(type(node.op))
        if fn is None:
            raise ValueError("Unsupported unary operator")
        return fn(operand)
    raise ValueError("Unsupported expression")


def calculate(expression: str) -> Dict[str, Any]:
    tree = ast.parse(expression, mode="eval")
    result = _eval(tree)
    return {"expression": expression, "result": result}


def handler(args: Dict[str, Any]) -> Dict[str, Any]:
    SchemaValidator(INPUT_SCHEMA).validate(args)
    result = calculate(args["expression"])
    SchemaValidator(OUTPUT_SCHEMA).validate(result)
    return result
