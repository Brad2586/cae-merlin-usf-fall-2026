import json
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "Pipeline"))
sys.path.insert(0, str(ROOT))

from audio_pipeline import AudioPipeline
from command_control import CommandMutex, UndoBuffer
from condition_engine import ConditionEngine
from parse_llm_output import LLMOutputParser
from command_registry import CommandRegistry
from readiness import check_runtime_readiness
import logger as merlin_logger
from Dashboard.settings_model import SettingsModel
from Dashboard.main import _python_script_command, _runtime_status_is_active
from Tools.audit_critical_catalog import audit
from Tools.command_generator import add_command, parse_value


class Speaker:
    def __init__(self):
        self.messages = []

    def say(self, message, priority="normal"):
        self.messages.append((time.monotonic(), message, priority))


class DashboardLaunchTests(unittest.TestCase):
    def test_source_dashboard_uses_current_python(self):
        script = ROOT / "Pipeline" / "main.py"
        with mock.patch.object(sys, "frozen", False, create=True):
            self.assertEqual(_python_script_command(script), [sys.executable, str(script)])

    def test_frozen_dashboard_uses_python_instead_of_its_own_executable(self):
        script = ROOT / "Pipeline" / "main.py"
        with (
            mock.patch.object(sys, "frozen", True, create=True),
            mock.patch("Dashboard.main.shutil.which", return_value=r"C:\Python311\python.exe"),
        ):
            self.assertEqual(
                _python_script_command(script),
                [r"C:\Python311\python.exe", str(script)],
            )

    def test_dashboard_detects_fresh_active_merlin_status(self):
        now = datetime.now(timezone.utc)
        status = {
            "merlin_state": "listening",
            "updated_at": (now - timedelta(seconds=2)).isoformat(),
        }
        self.assertTrue(_runtime_status_is_active(status, now))
        for state in (
            "wake_word_detected",
            "listening_for_command",
            "recording",
            "recording_complete",
            "transcribing",
            "awaiting_confirmation",
            "listening_for_confirmation",
            "recording_confirmation",
        ):
            status["merlin_state"] = state
            self.assertTrue(_runtime_status_is_active(status, now), state)
        status["updated_at"] = (now - timedelta(seconds=30)).isoformat()
        self.assertFalse(_runtime_status_is_active(status, now))

    def test_dashboard_renders_recording_stages_and_implemented_change(self):
        import tkinter as tk
        from Dashboard.main import MerlinDashboard, SUCCESS, DANGER

        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("Tk display unavailable")
        root.withdraw()
        try:
            with mock.patch.object(MerlinDashboard, "_poll_status", lambda self: None):
                app = MerlinDashboard(root)
            app._render_status({
                "merlin_state": "recording",
                "server_state": "connected",
                "active_model": "lenient",
                "message": "Recording command...",
                "requested_changes": [],
            })
            self.assertEqual(app.merlin_state.get(), "Recording...")
            self.assertIn("●", app.stage_pills[2].cget("text"))
            self.assertIn("✓", app.stage_pills[1].cget("text"))

            app._render_status({
                "merlin_state": "recording_complete",
                "server_state": "connected",
                "active_model": "lenient",
                "message": "Command recording complete.",
                "requested_changes": [],
            })
            self.assertEqual(app.merlin_state.get(), "Recording Complete")
            self.assertIn("●", app.stage_pills[3].cget("text"))
            self.assertIn("✓", app.stage_pills[2].cget("text"))

            app._render_status({
                "merlin_state": "listening",
                "server_state": "connected",
                "active_model": "lenient",
                "last_command": "Activate Engine 1 Fire Malfunction",
                "last_outcome": "verified",
                "last_change": "Engine 1 Flameout (MALF.FLAME_OUT[0]) = 1",
                "message": "Implemented: Engine 1 Flameout (MALF.FLAME_OUT[0]) = 1",
                "requested_changes": [{
                    "id": "c1",
                    "time": "2026-12-01T21:45:00-05:00",
                    "display_name": "Engine 1 Flameout",
                    "command_source": "Activate Engine 1 Fire Malfunction",
                    "variable": "MALF.FLAME_OUT",
                    "value": 1,
                    "dimensions": [0],
                    "outcome": "verified",
                }],
            })
            self.assertEqual(
                app.last_change.get(),
                "Engine 1 Flameout (MALF.FLAME_OUT[0]) = 1",
            )
            self.assertEqual(app.change_value_label.cget("fg"), SUCCESS)

            app._render_status({
                "merlin_state": "listening",
                "server_state": "connected",
                "active_model": "lenient",
                "last_outcome": "cancelled",
                "last_change": "None — critical command cancelled",
                "message": "Critical command cancelled.",
                "requested_changes": [],
            })
            self.assertEqual(app.last_change.get(), "None — critical command cancelled")
            self.assertEqual(app.change_value_label.cget("fg"), DANGER)
        finally:
            root.destroy()


class FireMalfunctionArrayTests(unittest.TestCase):
    def test_each_engine_updates_its_bit_and_preserves_the_other_engines(self):
        class ArrayClient:
            session_generation = 1

            def __init__(self):
                self.value = b"\x00\x00\x00\x00"
                self.calls = []

            def request_update(self, _list_type, _variables):
                return {"MALF.FLAME_OUT": {"value": self.value}}

            def set_variable(self, _list_type, _var_index, value, dimensions=None):
                self.calls.append((value, list(dimensions or [])))
                self.value = value

        class ConfirmingAudio:
            def listen_for_reply(self, timeout=5.0):
                return "confirm"

        client = ArrayClient()
        mappings = []
        for engine_index in range(4):
            for action, value in (("enable", 1), ("disable", 0)):
                mappings.append({
                    "alias": f"ENGINE_{engine_index + 1}_FLAME",
                    "action": action,
                    "variable": "MALF.FLAME_OUT",
                    "value": value,
                    "index": engine_index,
                    "time": 0,
                    "command_name": (
                        f"{action.title()} Engine {engine_index + 1} Fire Malfunction"
                    ),
                    "critical": True,
                })
        parser = LLMOutputParser(
            client,
            {
                "MALF.FLAME_OUT": {
                    "list_type": 0,
                    "index": 4,
                    "type": 1,
                    "num_dims": 1,
                    "dimensions": [4],
                    "common_name": "Engine Fire Malfunction",
                }
            },
            None,
            ConfirmingAudio(),
            Speaker(),
            None,
            mappings=mappings,
        )

        for engine_index in range(4):
            alias = f"ENGINE_{engine_index + 1}_FLAME"
            self.assertTrue(
                parser.set_llm_variable(
                    "MALF.FLAME_OUT", True, alias_name=alias
                )
            )
            expected = bytes(1 if i <= engine_index else 0 for i in range(4))
            self.assertEqual(client.value, expected)
            self.assertEqual(client.calls[-1], (expected, []))

        for engine_index in range(4):
            alias = f"ENGINE_{engine_index + 1}_FLAME"
            self.assertTrue(
                parser.set_llm_variable(
                    "MALF.FLAME_OUT", False, alias_name=alias
                )
            )
            expected = bytes(0 if i <= engine_index else 1 for i in range(4))
            self.assertEqual(client.value, expected)
            self.assertEqual(client.calls[-1], (expected, []))

        self.assertTrue(
            parser.set_llm_variable(
                "MALF.FLAME_OUT", True, alias_name="ENGINE_1_FLAME"
            )
        )
        self.assertEqual(client.value, b"\x01\x00\x00\x00")
        self.assertTrue(parser.undo_last())
        self.assertEqual(client.value, b"\x00\x00\x00\x00")
        self.assertEqual(client.calls[-1], (b"\x00\x00\x00\x00", []))


class ReplyAudio:
    def __init__(self, reply):
        self.reply = reply

    def listen_for_reply(self, timeout=5.0):
        return self.reply


class StatefulClient:
    def __init__(self, values):
        self.values = dict(values)
        self.calls = []
        self.session_generation = 1

    def request_update(self, _list_type, variables):
        return {
            item["name"]: {"value": self.values[item["name"]]}
            for item in variables if item["name"] in self.values
        }

    def set_variable(self, _list_type, var_index, value, dimensions=None):
        self.calls.append((var_index, value, list(dimensions or [])))
        for name, metadata in self.host.items():
            if metadata["index"] == var_index:
                self.values[name] = value
                break


def parser_for(values, metadata, **kwargs):
    client = StatefulClient(values)
    client.host = metadata
    speaker = Speaker()
    parser = LLMOutputParser(
        client, metadata, None, None, speaker, None, **kwargs
    )
    return parser, client, speaker


class SafetyAcceptanceTests(unittest.TestCase):
    def test_t2_2_equal_value_feedback_starts_under_one_second(self):
        host = {"A": {"list_type": 0, "index": 1, "type": 1, "num_dims": 0, "dimensions": [], "common_name": "A"}}
        parser, client, speaker = parser_for({"A": b"\x01"}, host)
        started = time.monotonic()
        self.assertTrue(parser.set_llm_variable("A", True))
        self.assertEqual(client.calls, [])
        self.assertLess(speaker.messages[0][0] - started, 1.0)
        self.assertIn("No change", speaker.messages[0][1])

    def test_t2_3_forty_toggle_transitions(self):
        host = {
            "REQUEST": {"list_type": 0, "index": 1, "type": 1, "num_dims": 0, "dimensions": [], "common_name": "Request"},
            "STATE": {"list_type": 0, "index": 2, "type": 1, "num_dims": 0, "dimensions": [], "common_name": "State"},
        }
        for _ in range(10):
            for current, requested in ((False, False), (False, True), (True, False), (True, True)):
                parser, client, _speaker = parser_for(
                    {"REQUEST": b"\x00", "STATE": bytes([current])}, host
                )
                self.assertTrue(parser.set_llm_variable(
                    "REQUEST", requested,
                    command_meta={"toggle": True, "state_variable": "STATE"},
                ))
                self.assertEqual(len(client.calls), 0 if current == requested else 1)

    def test_t2_8_undo_boundaries_and_conflict(self):
        now = [0.0]
        undo = UndoBuffer(clock=lambda: now[0])
        undo.remember("A", b"\x00", b"\x01", [], 1)
        for moment in (1.0, 29.0):
            now[0] = moment
            self.assertIsNotNone(undo.eligible(b"\x01", 1))
        now[0] = 30.01
        self.assertIsNone(undo.eligible(b"\x01", 1))
        undo.remember("A", b"\x00", b"\x01", [], 1)
        self.assertIsNone(undo.eligible(b"\x00", 1))
        self.assertIsNone(undo.eligible(b"\x01", 2))

    def test_t2_10_verification_matrix_and_t2_11_stop(self):
        host = {
            name: {"list_type": 0, "index": index, "type": 1, "num_dims": 0, "dimensions": [], "common_name": name}
            for index, name in enumerate(("A", "B", "C"), 1)
        }
        parser, client, _speaker = parser_for({"A": b"\x00", "B": b"\x00", "C": b"\x00"}, host)
        client.values["B"] = b"\x00"
        original_set = client.set_variable

        def fail_second(list_type, var_index, value, dimensions=None):
            if var_index == 2:
                client.calls.append((var_index, value, []))
                return
            original_set(list_type, var_index, value, dimensions)

        client.set_variable = fail_second
        payload = json.dumps({
            "Type": "command",
            "parameters_keys": ["A", "B", "C"],
            "parameters_values": [True, True, True],
        })
        self.assertFalse(parser.parse_LLM_output(payload))
        self.assertEqual([call[0] for call in client.calls], [1, 2])

    def test_t2_6_confirmation_and_t2_7_confidence(self):
        host = {"A": {"list_type": 0, "index": 1, "type": 1, "num_dims": 0, "dimensions": [], "common_name": "A"}}
        payload = json.dumps({
            "Type": "command", "parameters_keys": ["A"],
            "parameters_values": [True], "critical": True, "confidence": 0.8,
        })
        for reply, expected_calls in (("confirm", 1), ("no", 0), ("", 0), ("confirm engine two", 0)):
            parser, client, _speaker = parser_for({"A": b"\x00"}, host)
            parser.audio_pipeline = ReplyAudio(reply)
            parser.parse_LLM_output(payload)
            self.assertEqual(len(client.calls), expected_calls)
        for _ in range(200):
            parser, client, _speaker = parser_for({"A": b"\x00"}, host)
            accepted = parser.parse_LLM_output(json.dumps({
                "Type": "command", "parameters_keys": ["A"],
                "parameters_values": [True], "confidence": 0.8,
            }))
            self.assertTrue(accepted)
        parser, client, speaker = parser_for({"A": b"\x00"}, host)
        status_store = mock.Mock()
        parser.status_store = status_store
        self.assertFalse(parser.parse_LLM_output(json.dumps({
            "Type": "command", "parameters_keys": ["A"],
            "parameters_values": [True], "confidence": 0.59,
        })))
        self.assertEqual(client.calls, [])
        self.assertIn("repeat", speaker.messages[0][1].casefold())
        status_store.update.assert_called_once()
        self.assertEqual(
            status_store.update.call_args.kwargs["last_outcome"],
            "low_confidence",
        )

    def test_critical_confirmation_waits_for_tts_and_handles_punctuation_and_cancel(self):
        host = {"A": {"list_type": 0, "index": 1, "type": 1, "num_dims": 0, "dimensions": [], "common_name": "A"}}
        payload = json.dumps({
            "Type": "command", "parameters_keys": ["A"],
            "parameters_values": [True], "critical": True, "confidence": 0.85,
        })
        events = []

        class BlockingSpeaker:
            def wait_until_done(self):
                pass

            def say(self, message, wait=False, priority="normal"):
                events.append(("say", wait, priority, message))

        class RecordingAudio:
            def __init__(self, reply):
                self.reply = reply
                self.timeout = None

            def listen_for_reply(self, timeout=5.0):
                self.timeout = timeout
                events.append(("listen", timeout))
                return self.reply

        client = StatefulClient({"A": b"\x00"})
        client.host = host
        audio = RecordingAudio("Confirm!")
        status_store = mock.Mock()
        parser = LLMOutputParser(
            client,
            host,
            None,
            audio,
            BlockingSpeaker(),
            None,
            status_store=status_store,
            confirm_window_seconds=8.0,
        )
        with mock.patch("parse_llm_output.time.sleep"):
            self.assertTrue(parser.parse_LLM_output(payload))
        self.assertEqual(events[0][0], "say")
        self.assertTrue(events[0][1])
        self.assertEqual(events[1], ("listen", 8.0))
        self.assertEqual(len(client.calls), 1)

        events.clear()
        client = StatefulClient({"A": b"\x00"})
        client.host = host
        status_store = mock.Mock()
        parser = LLMOutputParser(
            client,
            host,
            None,
            RecordingAudio("no"),
            BlockingSpeaker(),
            None,
            status_store=status_store,
            confirm_window_seconds=6.0,
        )
        with mock.patch("parse_llm_output.time.sleep"):
            self.assertFalse(parser.parse_LLM_output(payload))
        self.assertEqual(client.calls, [])
        outcomes = [call.kwargs.get("last_outcome") for call in status_store.update.call_args_list]
        self.assertIn("awaiting_confirmation", outcomes)
        self.assertIn("cancelled", outcomes)


class ConditionAcceptanceTests(unittest.TestCase):
    def test_t3_2_fifteen_violations_make_zero_writes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "conditions.json"
            path.write_text(json.dumps({"conditions": [
                {"id": "req", "variable": "A", "type": "requires", "other": "B", "state": 1, "message": "B required"},
                {"id": "exc", "variable": "C", "type": "excludes", "other": "B", "state": 1, "message": "B excludes C"},
                {"id": "trans", "variable": "D", "type": "transitions", "allowed": [[0, 1]], "message": "transition blocked"},
            ]}), encoding="utf-8")
            engine = ConditionEngine(path, {"A", "B", "C", "D"})
            host = {
                name: {"list_type": 0, "index": index, "type": 1, "num_dims": 0, "dimensions": [], "common_name": name}
                for index, name in enumerate(("A", "B", "C", "D"), 1)
            }
            cases = [("A", b"\x01", {"A": b"\x00", "B": b"\x00"})] * 5
            cases += [("C", b"\x01", {"C": b"\x00", "B": b"\x01"})] * 5
            cases += [("D", b"\x00", {"D": b"\x01"})] * 5
            for variable, desired, values in cases:
                parser, client, speaker = parser_for(values, host, condition_engine=engine)
                self.assertEqual(parser.set_variable_if_changed(variable, desired), "failed")
                self.assertEqual(client.calls, [])
                self.assertTrue(speaker.messages)


class ToolAndDashboardAcceptanceTests(unittest.TestCase):
    def test_t6_2_two_hundred_suppression_operations_under_50ms(self):
        pipeline = AudioPipeline.__new__(AudioPipeline)
        pipeline.noise_reduction_enabled = True
        pipeline.highpass_cutoff_hz = 100.0
        pipeline._ambient_samples = 1
        pipeline.ambient_rms = 100.0
        pipeline.noise_gate_multiplier = 1.8
        audio = np.sin(np.linspace(0, 20, 1600)).astype(np.float32)
        durations = []
        for _ in range(200):
            started = time.perf_counter()
            pipeline._reduce_noise(audio)
            durations.append(time.perf_counter() - started)
        self.assertLessEqual(max(durations), 0.050)

    def test_t5_2_twenty_invalid_records(self):
        invalid = [
            ("boolean", value) for value in ("maybe", "2", "", "enabled-ish")
        ] + [
            ("int8", value) for value in ("128", "-129", "1.5", "x")
        ] + [
            ("int16", value) for value in ("32768", "-32769", "x", "1.2")
        ] + [
            ("pointer", value) for value in ("-1", "x", "1.1", "")
        ] + [
            ("float", value) for value in ("x", "", "one", "1,2")
        ]
        self.assertEqual(len(invalid), 20)
        for kind, value in invalid:
            with self.assertRaises((ValueError, TypeError)):
                parse_value(value, kind)

    def test_settings_validate_and_save_atomically(self):
        source = ROOT / "config" / "config.json"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_bytes(source.read_bytes())
            model = SettingsModel(path)
            values = model.values()
            values["safety.confidence_threshold"] = "0.7"
            model.save(values, json.dumps(model.data["variable_range"]))
            self.assertEqual(json.loads(path.read_text())["safety"]["confidence_threshold"], 0.7)
            with self.assertRaises(ValueError):
                model.save({**values, "safety.confidence_threshold": "2"}, "{}")
            self.assertEqual(json.loads(path.read_text())["safety"]["confidence_threshold"], 0.7)

    def test_s1_3_range_reason_and_sn5_missing_assets(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "commands.json"
            path.write_text(json.dumps({"commands": [{
                "name": "Set volume", "variable": "V",
                "value": {"param": True}, "range": [0, 1],
                "phrases": ["set volume to {value} percent"],
            }]}), encoding="utf-8")
            error = CommandRegistry(path).match("set volume to 101 percent")
            self.assertEqual(error["Type"], "error")
            self.assertIn("0 through 1", error["message"])
        faults = check_runtime_readiness({})
        self.assertGreaterEqual(len(faults), 5)

    def test_sn6_default_logging_redacts_transcripts(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "privacy.log"
            with mock.patch.object(merlin_logger, "_log_file_path", str(path)), \
                 mock.patch.object(
                     merlin_logger, "get_logging_settings",
                     return_value={"retain_transcripts": False},
                 ):
                merlin_logger.log("[TRANSCRIPTION_AFTER]", "secret spoken command")
                merlin_logger.log("[LLM_OUTPUT]", "secret model output")
            content = path.read_text(encoding="utf-8")
            self.assertNotIn("secret spoken command", content)
            self.assertNotIn("secret model output", content)
            self.assertIn("redacted", content)

    def test_critical_catalog_and_tutorial(self):
        errors = audit(ROOT / "config" / "mapping.xml", ROOT / "config" / "voice_commands.json")
        self.assertEqual(errors, [])
        tutorial = (ROOT / "Dashboard" / "tutorial.txt").read_text(encoding="utf-8")
        for topic in ("Start Merlin", "Critical commands", "Undo", "Settings", "Troubleshooting", "Privacy"):
            self.assertIn(topic, tutorial)

    def test_sn7_overlap_rejected_without_queue(self):
        gate = CommandMutex()
        owner = gate.try_acquire()
        rejected = [gate.try_acquire() for _ in range(20)]
        self.assertEqual(rejected, [None] * 20)
        gate.release(owner)
        self.assertIsNotNone(gate.try_acquire())


if __name__ == "__main__":
    unittest.main()
