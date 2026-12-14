"""JSON Schema validation for agent tool input/output.

Keeps the dependency surface tiny: validates against JSON Schema
draft-07 using only the standard library plus `jsonschema` when
available, falling back to a small built-in checker for the subset
agents actually use (type, required, properties, additionalProperties).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

try:  # pragma: no cover - optional dependency
    import jsonschema  # type: ignore

    _HAS_JSONSCHEMA = True
except Exception:  # pragma: no cover
    jsonschema = None  # type: ignore
    _HAS_JSONSCHEMA = False


class ValidationError(Exception):
    """Raised when agent input/output does not conform to a schema."""

    def __init__(self, message: str, path: Optional[List[str]] = None):
        super().__init__(message)
        self.path = path or []


class SchemaValidator:
    """Validate a JSON value against a JSON Schema dict.

    Uses `jsonschema` if installed, otherwise a small built-in validator
    covering the schema features agent tools actually declare.
    """

    def __init__(self, schema: Dict[str, Any]):
        self.schema = schema
        self._jsonschema_validator = None
        if _HAS_JSONSCHEMA:
            try:
                self._jsonschema_validator = jsonschema.Draft7Validator(schema)
            except Exception:
                self._jsonschema_validator = None

    def validate(self, value: Any) -> None:
        """Raise ValidationError if `value` does not match the schema."""
        if self._jsonschema_validator is not None:
            errors = list(self._jsonschema_validator.iter_errors(value))
            if errors:
                first = errors[0]
                raise ValidationError(first.message, list(first.path))
            return
        self._builtin_validate(value, self.schema, [])

    # ------------------------------------------------------------------
    # Built-in fallback validator (draft-07 subset)
    # ------------------------------------------------------------------

    def _builtin_validate(self, value: Any, schema: Dict[str, Any], path: List[str]) -> None:
        schema_type = schema.get("type")
        if schema_type:
            self._check_type(value, schema_type, path)

        if isinstance(value, dict):
            self._validate_object(value, schema, path)
        elif isinstance(value, list):
            self._validate_array(value, schema, path)

    def _check_type(self, value: Any, schema_type: str, path: List[str]) -> None:
        type_map = {
            "object": dict,
            "array": list,
            "string": str,
            "number": (int, float),
            "integer": int,
            "boolean": bool,
            "null": type(None),
        }
        expected = type_map.get(schema_type)
        if expected is not None and not isinstance(value, expected):
            # bool is a subclass of int; be strict about number vs integer
            if schema_type == "number" and isinstance(value, bool):
                raise ValidationError(f"Expected {schema_type} at {'.'.join(path) or 'root'}", path)
            if schema_type == "integer" and isinstance(value, bool):
                raise ValidationError(f"Expected {schema_type} at {'.'.join(path) or 'root'}", path)
            if not isinstance(value, expected):
                raise ValidationError(f"Expected {schema_type} at {'.'.join(path) or 'root'}", path)

    def _validate_object(self, value: dict, schema: Dict[str, Any], path: List[str]) -> None:
        required = schema.get("required", [])
        for key in required:
            if key not in value:
                raise ValidationError(f"Missing required property '{key}'", path + [key])

        properties = schema.get("properties", {})
        additional = schema.get("additionalProperties", True)

        for key, val in value.items():
            if key in properties:
                self._builtin_validate(val, properties[key], path + [key])
            else:
                if additional is False:
                    raise ValidationError(f"Additional property '{key}' not allowed", path + [key])
                if isinstance(additional, dict):
                    self._builtin_validate(val, additional, path + [key])

    def _validate_array(self, value: list, schema: Dict[str, Any], path: List[str]) -> None:
        items = schema.get("items")
        if items is not None:
            for idx, item in enumerate(value):
                self._builtin_validate(item, items, path + [str(idx)])
