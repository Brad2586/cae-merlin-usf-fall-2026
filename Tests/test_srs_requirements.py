import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from Pipeline.command_control import CommandMutex, UndoBuffer
from Pipeline.command_registry import CommandRegistry
from Pipeline.condition_engine import ConditionEngine
from Pipeline.number_parser import parse_spoken_number
from Tools.artifact_integrity import build_manifest, verify_manifest
from Tools.benchmark_llm import aggregate_model, select_model, summarize_run
from Tools.command_generator import add_command
import Tools.command_generator as command_generator
import config.config as config_module


class RuntimeRequirementTests(unittest.TestCase):
    def test_spoken_numbers_and_percent(self):
        self.assertEqual(float(parse_spoken_number("minus ninety nine point five")), -99.5)
        self.assertEqual(float(parse_spoken_number("thirty four percent")), 0.34)
        self.assertEqual(int(parse_spoken_number("ninety nine thousand nine hundred ninety nine")), 99999)
        with self.assertRaises(ValueError):
            parse_spoken_number("one point two three four")

    def test_parameterized_command(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "commands.json"
            path.write_text(json.dumps({"commands": [{
                "name": "Set volume", "variable": "VOLUME",
                "value": {"param": True, "range": [0, 1]},
                "range": [0, 1], "phrases": ["set volume to {value} percent"],
            }]}), encoding="utf-8")
            output = CommandRegistry(path).match("set volume to thirty four percent")
            self.assertEqual(output["parameters_values"], [0.34])
            self.assertEqual(
                CommandRegistry(path).match("set volume to 101 percent")["Type"],
                "error",
            )
            registry = CommandRegistry(path)
            for value in range(101):
                matched = registry.match(f"set volume to {value} percent")
                self.assertEqual(matched["parameters_values"], [value / 100])

    def test_conditions_cover_all_rule_types(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "conditions.json"
            path.write_text(json.dumps({"conditions": [
                {"id": "r", "variable": "A", "type": "requires", "other": "B", "state": 1},
                {"id": "e", "variable": "A", "type": "excludes", "other": "C", "state": 1},
                {"id": "t", "variable": "A", "type": "transitions", "allowed": [[0, 1], [1, 0]]},
            ]}), encoding="utf-8")
            engine = ConditionEngine(path, {"A", "B", "C"})
            self.assertIsNone(engine.check("A", 1, {"A": 0, "B": 1, "C": 0}))
            self.assertIsNotNone(engine.check("A", 1, {"A": 0, "B": 0, "C": 0}))
            self.assertIsNotNone(engine.check("A", 1, {"A": 0, "B": 1, "C": 1}))
            self.assertIsNotNone(engine.check("A", 0, {"A": 0, "B": 1, "C": 0}))

    def test_command_gate_and_undo_safety(self):
        gate = CommandMutex()
        owner = gate.try_acquire()
        self.assertIsNotNone(owner)
        self.assertIsNone(gate.try_acquire())
        gate.release(owner)
        undo = UndoBuffer()
        undo.remember("A", b"\x00", b"\x01", [], 2)
        self.assertIsNotNone(undo.eligible(b"\x01", 2))
        self.assertIsNone(undo.eligible(b"\x00", 2))

    def test_range_validation_rejects_malformed_startup_data(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            original = config_module._config_file
            try:
                config_module._config_file = path
                path.write_text('{"variable_range":{"double":{"V":[1,0]}}}', encoding="utf-8")
                with self.assertRaises(ValueError):
                    config_module.get_variable_ranges()
                path.write_text('{"variable_range":{"double":{"V":[0,1]}}}', encoding="utf-8")
                self.assertEqual(config_module.get_variable_ranges()["double"]["V"], [0, 1])
            finally:
                config_module._config_file = original


class DeliveryRequirementTests(unittest.TestCase):
    def test_generator_parameterized_safety_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            variables = root / "variables.xml"
            mapping = root / "mapping.xml"
            commands = root / "voice_commands.json"
            variables.write_text(
                '<variables>'
                '<variable name="VOLUME" type="double"/>'
                '<variable name="MALF_IF.TOGGLE_REQ" type="int32"/>'
                '<variable name="MALF.STATE" type="boolean"/>'
                '</variables>',
                encoding="utf-8",
            )
            commands.write_text('{"commands":[]}', encoding="utf-8")
            result = add_command(
                name="Set volume", variable="VOLUME", raw_value=None,
                phrases=["set volume to {value} percent"], value_range=[0, 1],
                delay=0.1, critical=False, variables_path=variables,
                mapping_path=mapping, commands_path=commands,
            )
            self.assertEqual(result["range"], [0, 1])
            self.assertEqual(result["delay"], 0.1)
            add_command(
                name="Toggle Custom Fault", variable="MALF_IF.TOGGLE_REQ", raw_value="399",
                phrases=["toggle custom fault"], delay=0.3, critical=True,
                toggle=True, state_variable="MALF.STATE",
                variables_path=variables, mapping_path=mapping, commands_path=commands,
            )
            registry = CommandRegistry(commands, mapping)
            matched_param = registry.match("set volume to 50 percent")
            self.assertEqual(matched_param["parameters_values"], [0.5])
            self.assertEqual(matched_param["delay"], 0.1)
            self.assertEqual(registry.match("set volume to 101 percent")["Type"], "error")
            matched_toggle = registry.match("toggle custom fault")
            self.assertEqual(matched_toggle["parameters_values"], [399])
            self.assertEqual(matched_toggle["delay"], 0.3)
            self.assertTrue(matched_toggle["critical"])
            self.assertTrue(matched_toggle["toggle"])
            self.assertEqual(matched_toggle["state_variable"], "MALF.STATE")

    def test_manifest_accepts_valid_and_rejects_tamper(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            artifact = root / "model.bin"
            artifact.write_bytes(b"approved")
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps(build_manifest([artifact], root)), encoding="utf-8")
            self.assertEqual(verify_manifest(manifest, root), [])
            artifact.write_bytes(b"tampered")
            self.assertTrue(verify_manifest(manifest, root))

    def test_generator_rolls_back_cross_file_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            variables = root / "variables.xml"
            mapping = root / "mapping.xml"
            commands = root / "voice_commands.json"
            variables.write_text("<variables/>", encoding="utf-8")
            mapping.write_text("<mappings/>", encoding="utf-8")
            commands.write_text('{"commands":[]}', encoding="utf-8")
            original_variables = variables.read_text(encoding="utf-8")
            original_mapping = mapping.read_text(encoding="utf-8")
            real_write = command_generator._atomic_write
            calls = 0

            def fail_second(path, content):
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise OSError("injected replacement failure")
                return real_write(path, content)

            with mock.patch.object(command_generator, "_atomic_write", side_effect=fail_second):
                with self.assertRaises(OSError):
                    add_command(
                        name="Test", variable="NEW", raw_value="1",
                        phrases=["test command"], variable_type="int32",
                        variables_path=variables, mapping_path=mapping,
                        commands_path=commands,
                    )
            self.assertEqual(variables.read_text(encoding="utf-8"), original_variables)
            self.assertEqual(mapping.read_text(encoding="utf-8"), original_mapping)

    def test_benchmark_aggregation_and_selection(self):
        run = summarize_run(196, 200, [0.1, 0.2, 0.3], 100, 50)
        candidate = aggregate_model("model-a", "Apache-2.0", [run, run, run])
        self.assertIs(select_model([candidate], 3.0, 8_000_000_000, 6_000_000_000), candidate)


if __name__ == "__main__":
    unittest.main()
