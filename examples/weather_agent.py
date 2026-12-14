"""Example agent tool: weather lookup.

Agents import this, hand it to a Registry, and the Gateway validates
every call against the declared JSON Schema. No screen-scraping, no
guessing — a typed contract both sides honor.
"""

from __future__ import annotations

from typing import Any, Dict

from agent_software.models import Tool
from agent_software.schema import SchemaValidator

INPUT_SCHEMA = {
    "type": "object",
    "properties": {"city": {"type": "string"}},
    "required": ["city"],
    "additionalProperties": False,
}

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "city": {"type": "string"},
        "temp_c": {"type": "number"},
        "condition": {"type": "string"},
    },
    "required": ["city", "temp_c", "condition"],
    "additionalProperties": False,
}

TOOL = Tool(
    name="get_weather",
    description="Current weather for a city (typed contract for agents).",
    input_schema=INPUT_SCHEMA,
    output_schema=OUTPUT_SCHEMA,
)


def get_weather(city: str) -> Dict[str, Any]:
    """Placeholder: in production this calls a real weather provider."""
    # Deterministic stub so the example is runnable offline.
    seed = sum(ord(c) for c in city)
    temp = 10 + (seed % 20)
    condition = ["clear", "cloudy", "rainy"][seed % 3]
    return {"city": city, "temp_c": float(temp), "condition": condition}


def handler(args: Dict[str, Any]) -> Dict[str, Any]:
    """Agent-entrypoint: validate input, run, validate output."""
    SchemaValidator(INPUT_SCHEMA).validate(args)
    result = get_weather(args["city"])
    SchemaValidator(OUTPUT_SCHEMA).validate(result)
    return result


if __name__ == "__main__":
    print(handler({"city": "Berlin"}))
