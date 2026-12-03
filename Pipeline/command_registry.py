"""Runtime registry for user-defined voice commands."""

from __future__ import annotations

from decimal import Decimal
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from Pipeline.number_parser import coerce_number, parse_spoken_number


def normalize_phrase(phrase: str) -> str:
    """Normalize speech text so punctuation and capitalization do not matter."""
    return " ".join(re.findall(r"[a-z0-9]+", phrase.casefold()))


_ENGINE_FIRE_NAME = re.compile(
    r"^(Activate|Deactivate) Engine (\d+) Fire Malfunction$"
)
_ENGINE_MALFUNCTION_NAME = re.compile(
    r"^(Activate|Deactivate) Engine (\d+) Malfunction$"
)


_NUMBER_WORDS = {"1": "one", "2": "two", "3": "three", "4": "four"}


def _number_forms(engine_number: str) -> list[str]:
    forms = [engine_number]
    word = _NUMBER_WORDS.get(engine_number)
    if word:
        forms.append(word)
    return forms


def engine_fire_phrases(engine_number: str, enabled: bool) -> list[str]:
    """Spoken forms for one engine's flameout flag."""
    phrases = []
    for number in _number_forms(engine_number):
        if enabled:
            phrases.extend([
                f"activate engine {number} fire malfunction",
                f"activate engine fire malfunction {number}",
                f"engine {number} fire malfunction",
                f"engine fire malfunction {number}",
                f"activate engine {number} flameout",
                f"engine {number} flameout",
            ])
        else:
            phrases.extend([
                f"deactivate engine {number} fire malfunction",
                f"deactivate engine fire malfunction {number}",
                f"clear engine {number} fire malfunction",
                f"deactivate engine {number} flameout",
                f"engine {number} flameout off",
            ])
    return phrases


def engine_malfunction_phrases(engine_number: str, enabled: bool) -> list[str]:
    """Spoken forms for one engine's instructor malfunction code."""
    phrases = []
    for number in _number_forms(engine_number):
        if enabled:
            phrases.extend([
                f"activate engine {number} malfunction",
                f"activate engine malfunction {number}",
                f"engine {number} malfunction",
                f"engine malfunction {number}",
            ])
        else:
            phrases.extend([
                f"deactivate engine {number} malfunction",
                f"deactivate engine malfunction {number}",
                f"clear engine {number} malfunction",
                f"engine {number} malfunction off",
            ])
    return phrases


def mapping_phrase_variants(command_name: str) -> list[str]:
    """Create common voice phrasings for a mapping.xml command name."""
    phrases = [command_name]
    substitutions = {
        "Activate ": ("Enable ", "Turn on ", "Trigger "),
        "Deactivate ": ("Disable ", "Turn off ", "Clear "),
        "Enable ": ("Turn on ",),
        "Disable ": ("Turn off ",),
    }
    for prefix, replacements in substitutions.items():
        if command_name.startswith(prefix):
            remainder = command_name[len(prefix):]
            phrases.extend(replacement + remainder for replacement in replacements)
            if remainder.endswith(" Freeze"):
                subject = remainder[:-len(" Freeze")]
                if prefix == "Enable ":
                    phrases.extend((remainder + " on", "Freeze " + subject))
                elif prefix == "Disable ":
                    phrases.extend((remainder + " off", "Unfreeze " + subject))
            break
    return phrases


class CommandRegistry:
    """Load and match generated commands without requiring LLM retraining."""

    def __init__(self, path: str | Path, mapping_path: str | Path | None = None):
        self.path = Path(path)
        self.mapping_path = Path(mapping_path) if mapping_path else None
        self.commands: list[dict[str, Any]] = []
        self._phrase_index: dict[str, dict[str, Any]] = {}
        self._templates: list[tuple[re.Pattern[str], dict[str, Any], bool]] = []
        self._template_keys: set[str] = set()
        self.reload()

    def reload(self) -> None:
        commands: list[dict[str, Any]] = []
        if self.path.exists():
            with self.path.open("r", encoding="utf-8") as file:
                commands = json.load(file).get("commands", [])
        if not isinstance(commands, list):
            raise ValueError(f"'commands' must be a list in {self.path}")

        phrase_index: dict[str, dict[str, Any]] = {}
        templates: list[tuple[re.Pattern[str], dict[str, Any], bool]] = []
        template_keys: set[str] = set()
        for command in commands:
            if not isinstance(command, dict):
                raise ValueError(f"Each command must be an object in {self.path}")
            if not command.get("variable") or "value" not in command:
                raise ValueError("Each generated command needs a variable and value")

            for phrase in command.get("phrases", []):
                if "{value}" in str(phrase):
                    normalized_template = normalize_phrase(str(phrase).replace("{value}", "VALUE"))
                    escaped = re.escape(normalized_template).replace("value", r"(?P<value>.+)")
                    templates.append((
                        re.compile(rf"^{escaped}$"),
                        command,
                        "percent" in normalize_phrase(str(phrase)),
                    ))
                    template_keys.add(normalized_template)
                    continue
                normalized = normalize_phrase(str(phrase))
                if not normalized:
                    continue
                if normalized in phrase_index:
                    raise ValueError(f"Duplicate generated command phrase: {phrase!r}")
                phrase_index[normalized] = command

        # Every command name in mapping.xml is also an immediate voice phrase.
        # This bypasses the LLM for standard simulator commands while generated
        # commands above retain priority if a phrase intentionally overlaps.
        flame_enable_aliases: list[str] = []
        flame_disable_aliases: list[str] = []
        if self.mapping_path and self.mapping_path.exists():
            mapping_root = ET.parse(self.mapping_path).getroot()
            for element in mapping_root.iter("command"):
                name = (element.findtext("name") or "").strip()
                variable = (element.findtext("variable") or "").strip()
                raw_value = (element.findtext("value") or "").strip()
                alias = (element.findtext("alias") or "").strip()
                action = (element.findtext("action") or "").strip().lower()
                delay_text = (element.findtext("time") or "0").strip()
                critical_text = (element.findtext("critical") or "").strip().casefold()
                toggle_text = (element.findtext("toggle") or "").strip().casefold()
                state_variable = (element.findtext("state_variable") or "").strip()
                index_text = (element.findtext("index") or "").strip()
                if not name or not variable:
                    continue
                # Generated commands carry their exact phrases, metadata, and typed or parameterized value.
                phrases = [p.text.strip() for p in element.findall("phrase") if p.text and p.text.strip()]
                if phrases:
                    value_element = element.find("value")
                    if value_element is None:
                        continue
                    is_param = (value_element.get("param") or "").strip().casefold() in {"1", "true", "yes"}
                    if is_param:
                        range_min = value_element.get("min")
                        range_max = value_element.get("max")
                        if range_min is None or range_max is None:
                            continue
                        bounds = [
                            coerce_number(Decimal(range_min)),
                            coerce_number(Decimal(range_max)),
                        ]
                        value: Any = {"param": True, "range": bounds}
                    else:
                        if not raw_value:
                            continue
                        value_type = (value_element.get("type") or "").strip().casefold()
                        if value_type == "boolean":
                            value = {"true": True, "false": False}[raw_value.lower()]
                        elif value_type in {"float", "double"}:
                            value = float(raw_value)
                        elif value_type == "char":
                            value = raw_value
                        else:
                            value = int(raw_value)
                    command: dict[str, Any] = {
                        "name": name,
                        "variable": variable,
                        "value": value,
                        "phrases": phrases,
                        "delay": float(delay_text),
                        "critical": critical_text in {"1", "true", "yes"},
                        "toggle": toggle_text in {"1", "true", "yes"},
                    }
                    if is_param:
                        command["range"] = value["range"]
                    if state_variable:
                        command["state_variable"] = state_variable
                    indices_text = (element.findtext("indices") or "").strip()
                    if indices_text:
                        command["indices"] = [int(i) for i in indices_text.split()]
                    elif index_text:
                        command["indices"] = [int(index_text)]
                    commands.append(command)
                    for phrase in phrases:
                        if "{value}" in phrase:
                            normalized_template = normalize_phrase(phrase.replace("{value}", "VALUE"))
                            escaped = re.escape(normalized_template).replace("value", r"(?P<value>.+)")
                            templates.append((
                                re.compile(rf"^{escaped}$"),
                                command,
                                "percent" in normalize_phrase(phrase),
                            ))
                            template_keys.add(normalized_template)
                            continue
                        normalized = normalize_phrase(phrase)
                        if normalized:
                            phrase_index.setdefault(normalized, command)
                    continue

                if not raw_value:
                    continue

                try:
                    value: Any = int(raw_value)
                except ValueError:
                    try:
                        value = float(raw_value)
                    except ValueError:
                        value = raw_value

                phrases = mapping_phrase_variants(name)
                critical = critical_text in {"1", "true", "yes"} or bool(
                    re.search(r"(malf|fail|fire|emer)", name, re.I)
                )
                metadata = {
                    "delay": float(delay_text),
                    "critical": critical,
                    "toggle": toggle_text in {"1", "true", "yes"},
                    "state_variable": state_variable or None,
                    "indices": [int(index_text)] if index_text else None,
                }
                fire_name = _ENGINE_FIRE_NAME.match(name)
                malfunction_name = _ENGINE_MALFUNCTION_NAME.match(name)
                if fire_name and alias:
                    enabled = fire_name.group(1) == "Activate"
                    phrases.extend(engine_fire_phrases(fire_name.group(2), enabled))
                    mapped_command = {
                        "name": name,
                        "phrases": phrases,
                        "variable": alias,
                        "value": enabled,
                        **metadata,
                    }
                    if enabled:
                        flame_enable_aliases.append(alias)
                    else:
                        flame_disable_aliases.append(alias)
                else:
                    if malfunction_name:
                        enabled = malfunction_name.group(1) == "Activate"
                        phrases.extend(
                            engine_malfunction_phrases(
                                malfunction_name.group(2), enabled
                            )
                        )
                    mapped_command = {
                        "name": name,
                        "phrases": phrases,
                        "variable": variable,
                        "value": value,
                        **metadata,
                    }
                    if action:
                        mapped_command["action"] = action
                for phrase in mapped_command["phrases"]:
                    phrase_index.setdefault(normalize_phrase(phrase), mapped_command)

            self._add_flameout_group(
                phrase_index,
                "Activate Engine Fire Malfunction",
                [
                    "activate engine fire malfunction",
                    "activate fire malfunction",
                    "turn on engine fire malfunction",
                    "engine fire malfunction on",
                    "activate engine flameout",
                ],
                flame_enable_aliases,
                True,
            )
            self._add_flameout_group(
                phrase_index,
                "Deactivate Engine Fire Malfunction",
                [
                    "deactivate engine fire malfunction",
                    "deactivate fire malfunction",
                    "turn off engine fire malfunction",
                    "engine fire malfunction off",
                    "clear engine fire malfunction",
                ],
                flame_disable_aliases,
                False,
            )

        self.commands = commands
        self._phrase_index = phrase_index
        self._templates = templates
        self._template_keys = template_keys

    def has_phrase(self, phrase: str) -> bool:
        """Return True if a literal phrase or {value} template is already registered."""
        if "{value}" in phrase:
            return normalize_phrase(phrase.replace("{value}", "VALUE")) in self._template_keys
        normalized = normalize_phrase(phrase)
        if not normalized:
            return False
        if normalized in self._phrase_index:
            return True
        return any(pattern.match(normalized) for pattern, _, _ in self._templates)

    @staticmethod
    def _add_flameout_group(phrase_index, name, phrases, aliases, enabled):
        """Map an engine-less fire phrase onto every flameout flag."""
        if len(aliases) != 4:
            return
        grouped_command = {
            "name": name,
            "phrases": phrases,
            "parameters": [
                {"variable": alias, "value": enabled} for alias in aliases
            ],
        }
        for phrase in phrases:
            phrase_index.setdefault(normalize_phrase(phrase), grouped_command)

    def match(self, transcript: str) -> dict[str, Any] | None:
        """Return parser-compatible command JSON for an exact spoken phrase."""
        command = self._phrase_index.get(normalize_phrase(transcript))
        parsed_value = None
        if command is None:
            normalized = normalize_phrase(transcript)
            for pattern, candidate, percent_value in self._templates:
                template_match = pattern.match(normalized)
                if template_match is None:
                    continue
                try:
                    parsed_value = coerce_number(
                        parse_spoken_number(
                            template_match.group("value")
                            + (" percent" if percent_value else "")
                        )
                    )
                except ValueError as exc:
                    return {
                        "Type": "error",
                        "message": f"Invalid numeric value: {exc}",
                    }
                value_definition = candidate.get("value", {})
                bounds = candidate.get("range") or (
                    value_definition.get("range")
                    if isinstance(value_definition, dict) else None
                )
                if bounds and not (bounds[0] <= parsed_value <= bounds[1]):
                    return {
                        "Type": "error",
                        "message": (
                            f"Value {parsed_value} is out of range. "
                            f"Permitted range is {bounds[0]} through {bounds[1]}."
                        ),
                    }
                command = candidate
                break
        if command is None:
            return None

        parameters = command.get("parameters")
        if parameters:
            output = {
                "Type": "command",
                "command_name": command.get("name", "Generated command"),
                "parameters_keys": [item["variable"] for item in parameters],
                "parameters_values": [item["value"] for item in parameters],
            }
            return self._with_metadata(output, command)

        output: dict[str, Any] = {
            "Type": "command",
            "command_name": command.get("name", "Generated command"),
            "parameters_keys": [command["variable"]],
            "parameters_values": [
                parsed_value if parsed_value is not None else command["value"]
            ],
        }
        indices = command.get("indices")
        if indices is not None:
            output["parameters_meta"] = [
                {"key": command["variable"], "indices": indices}
            ]
        return self._with_metadata(output, command)

    @staticmethod
    def _with_metadata(output: dict[str, Any], command: dict[str, Any]) -> dict[str, Any]:
        for key in ("delay", "critical", "toggle", "state_variable", "confidence"):
            if key in command:
                output[key] = command[key]
        return output
