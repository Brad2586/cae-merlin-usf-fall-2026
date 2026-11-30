"""Configuration-driven requires/excludes/transitions checks for SRS R3."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class ConditionEngine:
    def __init__(self, path: str | Path, known_variables: set[str]):
        self.path = Path(path)
        self.known_variables = set(known_variables)
        self.rules: dict[str, list[dict[str, Any]]] = {}
        self.errors: list[str] = []
        self.reload()

    def reload(self) -> None:
        self.rules = {}
        self.errors = []
        if not self.path.exists():
            return
        data = json.loads(self.path.read_text(encoding="utf-8"))
        for rule in data.get("conditions", []):
            try:
                self._validate(rule)
            except ValueError as exc:
                self.errors.append(str(exc))
                continue
            self.rules.setdefault(rule["variable"], []).append(dict(rule))

    def _validate(self, rule: dict[str, Any]) -> None:
        kind = rule.get("type")
        variable = rule.get("variable")
        if kind not in {"requires", "excludes", "transitions"}:
            raise ValueError(f"unknown condition type: {kind!r}")
        if variable not in self.known_variables:
            raise ValueError(f"unknown condition variable: {variable!r}")
        if kind in {"requires", "excludes"}:
            other = rule.get("other")
            if other not in self.known_variables:
                raise ValueError(f"unknown referenced variable: {other!r}")
            if "state" not in rule:
                raise ValueError(f"{kind} condition requires a state")
        else:
            allowed = rule.get("allowed")
            if not isinstance(allowed, list) or not allowed:
                raise ValueError("transitions condition requires a non-empty allowed list")

    def check(
        self, variable: str, requested: Any, current: dict[str, Any]
    ) -> str | None:
        """Return a rule-specific refusal reason, or None when permitted."""
        for rule in self.rules.get(variable, []):
            kind = rule["type"]
            message = rule.get("message") or f"Blocked by condition {rule.get('id', kind)}"
            if kind in {"requires", "excludes"}:
                other = rule["other"]
                if other not in current:
                    return f"{message}: current state for {other} is unavailable"
                matches = current[other] == rule["state"]
                if (kind == "requires" and not matches) or (kind == "excludes" and matches):
                    return message
            elif variable not in current:
                return f"{message}: current state for {variable} is unavailable"
            elif [current[variable], requested] not in rule["allowed"]:
                return message
        return None
