"""Runtime dependency preflight used to disable unsafe voice dispatch (SN5)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Mapping

from config.config import load_full_config, validate_config


REQUIRED_PATH_KEYS = (
    "MODEL_PATHS",
    "VARIATIONS_PATH",
    "VOICE_COMMANDS_PATH",
    "MAPPING_PATH",
    "XML_PATH",
)


def check_runtime_readiness(paths: Mapping[str, object]) -> list[str]:
    faults: list[str] = []
    for key in REQUIRED_PATH_KEYS:
        value = paths.get(key)
        candidates = value if isinstance(value, list) else [value]
        if not value or any(not Path(str(candidate)).exists() for candidate in candidates):
            faults.append(f"required asset is unavailable: {key}")
    for key in ("GGUF_MODEL_PATH_STRICT", "GGUF_MODEL_PATH_LENIENT"):
        value = paths.get(key)
        if value and not Path(str(value)).exists():
            faults.append(f"language model is unavailable: {key}")
    config_path = Path(__file__).resolve().parent.parent / "config" / "config.json"
    try:
        validate_config(load_full_config(config_path))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        faults.append(f"configuration is unavailable or invalid: {exc}")
    return faults


def check_audio_input() -> list[str]:
    try:
        import pyaudio
        audio = pyaudio.PyAudio()
        try:
            info = audio.get_default_input_device_info()
            if int(info.get("maxInputChannels", 0)) < 1:
                return ["audio input has no capture channels"]
        finally:
            audio.terminate()
    except (ImportError, OSError) as exc:
        return [f"audio input is unavailable: {exc}"]
    return []
