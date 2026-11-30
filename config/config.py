# config.py
import json
from pathlib import Path

from config.atomic_io import atomic_write_text

_config_file = Path(__file__).parent / "config.json"

# Defaults
_mode = "lenient"
_tts_mode = "normal"

# Initialize from the JSON file at import time
try:
    with open(_config_file, "r") as f:
        data = json.load(f)
        _mode = data.get("mode", _mode)
        if _mode not in ["strict", "lenient"]:
            _mode = "lenient"

        _tts_mode = data.get("tts_mode", _tts_mode)
        if _tts_mode not in ["minimal", "normal", "fast"]:
            raise ValueError(f"Invalid tts_mode in config: {_tts_mode}")

except FileNotFoundError:
    pass  # keep defaults
except json.JSONDecodeError:
    pass  # keep defaults


def load_config(path=None):
    """Reload config from file."""
    global _mode, _tts_mode
    config_path = path or _config_file
    with open(config_path, "r") as f:
        data = json.load(f)

    mode = data.get("mode", "lenient")
    if mode not in ["strict", "lenient"]:
        raise ValueError("Invalid mode in config")
    _mode = mode

    tts_mode = data.get("tts_mode", "normal")
    if tts_mode not in ["minimal", "normal", "fast"]:
        raise ValueError("Invalid tts_mode in config")
    _tts_mode = tts_mode


def load_full_config(path=None):
    with open(path or _config_file, "r", encoding="utf-8") as file:
        return json.load(file)


def validate_config(data):
    if not isinstance(data, dict):
        raise ValueError("configuration must be a JSON object")
    if data.get("mode", "lenient") not in {"strict", "lenient"}:
        raise ValueError("mode must be strict or lenient")
    if data.get("tts_mode", "normal") not in {"minimal", "normal", "fast"}:
        raise ValueError("tts_mode must be minimal, normal, or fast")

    numeric_bounds = {
        ("audio", "speech_start_timeout"): (0.5, 30.0),
        ("audio", "end_silence_duration"): (0.3, 5.0),
        ("audio", "pre_speech_buffer"): (0.0, 2.0),
        ("audio", "vad_aggressiveness"): (0, 3),
        ("audio", "noise_gate_multiplier"): (1.0, 10.0),
        ("audio", "highpass_cutoff_hz"): (0.0, 3000.0),
        ("communication", "reconnect_initial_delay"): (0.1, 5.0),
        ("communication", "reconnect_max_delay"): (0.1, 5.0),
        ("communication", "reconnect_backoff"): (1.0, 5.0),
        ("communication", "keep_alive_interval"): (1.0, 10.0),
        ("communication", "io_timeout"): (0.1, 10.0),
        ("safety", "confidence_threshold"): (0.0, 1.0),
        ("safety", "confirm_window_s"): (1.0, 30.0),
        ("safety", "cancel_window_s"): (1.0, 300.0),
        ("safety", "verify_timeout_ms"): (1, 5000),
    }
    for (section, key), (low, high) in numeric_bounds.items():
        if key not in data.get(section, {}):
            continue
        value = data[section][key]
        if not isinstance(value, (int, float)) or not low <= value <= high:
            raise ValueError(f"{section}.{key} must be between {low} and {high}")

    ranges = data.get("variable_range", {})
    if not isinstance(ranges, dict):
        raise ValueError("variable_range must be an object")
    for type_name, definitions in ranges.items():
        if not isinstance(definitions, dict):
            raise ValueError(f"variable_range.{type_name} must be an object")
        if type_name == "char":
            continue
        for variable, bounds in definitions.items():
            if (
                not isinstance(bounds, list) or len(bounds) != 2
                or not all(isinstance(item, (int, float)) for item in bounds)
                or bounds[0] > bounds[1]
            ):
                raise ValueError(f"invalid range for {variable}: {bounds!r}")
    return data


def save_config(data, path=None):
    validate_config(data)
    target = Path(path or _config_file)
    atomic_write_text(target, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def get_mode():
    return _mode


def is_strict():
    return _mode == "strict"


def set_mode(new_mode):
    global _mode
    if new_mode not in ["strict", "lenient"]:
        raise ValueError("Invalid mode")
    _mode = new_mode


def get_tts_mode():
    return _tts_mode


def get_variable_ranges():
    """Return validated variable ranges; malformed definitions fail at startup."""
    with open(_config_file, "r") as f:
        ranges = json.load(f).get("variable_range", {})
    if not isinstance(ranges, dict):
        raise ValueError("variable_range must be an object")
    for type_name, definitions in ranges.items():
        if not isinstance(definitions, dict):
            raise ValueError(f"variable_range.{type_name} must be an object")
        if type_name == "char":
            continue
        for variable, bounds in definitions.items():
            if (
                not isinstance(bounds, list) or len(bounds) != 2
                or not all(isinstance(item, (int, float)) for item in bounds)
                or bounds[0] > bounds[1]
            ):
                raise ValueError(f"invalid range for {variable}: {bounds!r}")
    return ranges


def get_audio_settings():
    """Return voice-capture settings with safe defaults."""
    defaults = {
        "speech_start_timeout": 5.0,
        "end_silence_duration": 0.75,
        "pre_speech_buffer": 0.3,
        "whisper_beam_size": 3,
        "noise_reduction_enabled": True,
        "vad_aggressiveness": 2,
        "speech_confirmation_frames": 3,
        "minimum_command_duration": 0.25,
        "noise_gate_multiplier": 1.8,
        "highpass_cutoff_hz": 100,
    }
    try:
        with open(_config_file, "r") as f:
            data = json.load(f)
        configured = data.get("audio", {})
        if isinstance(configured, dict):
            defaults.update(
                {key: configured[key] for key in defaults if key in configured}
            )
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    return defaults


def get_communication_settings():
    """Return automatic reconnect settings with safe defaults."""
    defaults = {
        "auto_reconnect": True,
        "reconnect_initial_delay": 1.0,
        "reconnect_max_delay": 5.0,
        "reconnect_backoff": 2.0,
        "reconnect_max_attempts": 0,
        "keep_alive_interval": 5.0,
        "io_timeout": 3.0,
    }
    try:
        with open(_config_file, "r") as f:
            data = json.load(f)
        configured = data.get("communication", {})
        if isinstance(configured, dict):
            defaults.update(
                {key: configured[key] for key in defaults if key in configured}
            )
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    return defaults


def get_safety_settings():
    defaults = {
        "confidence_threshold": 0.60,
        "confirm_window_s": 5.0,
        "cancel_window_s": 30.0,
        "verify_timeout_ms": 300,
        "reject_overlapping": True,
    }
    try:
        with open(_config_file, "r") as f:
            configured = json.load(f).get("safety", {})
        if isinstance(configured, dict):
            defaults.update({key: configured[key] for key in defaults if key in configured})
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    return defaults


def get_logging_settings():
    defaults = {"retain_transcripts": False, "retain_audio": False}
    try:
        with open(_config_file, "r") as f:
            configured = json.load(f).get("logging", {})
        if isinstance(configured, dict):
            defaults.update({key: bool(configured[key]) for key in defaults if key in configured})
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    return defaults