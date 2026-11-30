"""Headless settings model shared by the Tk dashboard and tests."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from config.config import load_full_config, save_config, validate_config


COMMON_FIELDS = (
    ("mode", "Model mode", "choice", ("strict", "lenient")),
    ("tts_mode", "Voice feedback", "choice", ("minimal", "normal", "fast")),
    ("safety.confidence_threshold", "Command confidence", "float", None),
    ("audio.noise_gate_multiplier", "Noise gate multiplier", "float", None),
    ("audio.vad_aggressiveness", "VAD aggressiveness", "int", None),
    ("communication.auto_reconnect", "Automatic reconnect", "bool", None),
)

ADVANCED_FIELDS = (
    ("audio.end_silence_duration", "End silence (seconds)", "float", None),
    ("communication.keep_alive_interval", "Keep-alive (seconds)", "float", None),
    ("communication.io_timeout", "Host I/O timeout (seconds)", "float", None),
    ("communication.reconnect_initial_delay", "First retry delay", "float", None),
    ("communication.reconnect_max_delay", "Maximum retry delay", "float", None),
    ("safety.confirm_window_s", "Confirmation window", "float", None),
    ("safety.cancel_window_s", "Undo window", "float", None),
    ("logging.retain_transcripts", "Retain transcripts (diagnostic)", "bool", None),
)


def get_nested(data: dict, dotted: str):
    value = data
    for part in dotted.split("."):
        value = value[part]
    return value


def set_nested(data: dict, dotted: str, value) -> None:
    parts = dotted.split(".")
    target = data
    for part in parts[:-1]:
        target = target.setdefault(part, {})
    target[parts[-1]] = value


def parse_value(raw, kind: str):
    if kind == "bool":
        if isinstance(raw, bool):
            return raw
        if str(raw).casefold() not in {"true", "false", "1", "0", "yes", "no"}:
            raise ValueError(f"expected true or false, got {raw!r}")
        return str(raw).casefold() in {"true", "1", "yes"}
    if kind == "int":
        return int(raw)
    if kind == "float":
        return float(raw)
    return str(raw)


class SettingsModel:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.data = load_full_config(self.path)

    def values(self) -> dict[str, object]:
        return {
            dotted: get_nested(self.data, dotted)
            for dotted, _label, _kind, _choices in COMMON_FIELDS + ADVANCED_FIELDS
        }

    def save(self, raw_values: dict[str, object], variable_ranges_text: str) -> None:
        candidate = deepcopy(self.data)
        definitions = {
            dotted: kind
            for dotted, _label, kind, _choices in COMMON_FIELDS + ADVANCED_FIELDS
        }
        for dotted, raw in raw_values.items():
            if dotted in definitions:
                set_nested(candidate, dotted, parse_value(raw, definitions[dotted]))
        candidate["variable_range"] = json.loads(variable_ranges_text)
        validate_config(candidate)
        save_config(candidate, self.path)
        self.data = candidate
