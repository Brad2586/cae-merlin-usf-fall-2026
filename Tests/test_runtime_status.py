import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from Pipeline.runtime_status import RuntimeStatus


class RuntimeStatusTests(unittest.TestCase):
    def test_status_and_requested_changes_are_persisted(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "runtime_status.json"
            status = RuntimeStatus(path, max_changes=2)
            status.reset_session(active_model="lenient")
            status.update(server_state="connected")
            status.record_command("freeze altitude", "Enable Altitude Freeze")
            status.record_change(
                "MODE_IF.ALT_FRZ_REQ",
                1,
                display_name="Altitude Freeze",
            )

            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(saved["active_model"], "lenient")
            self.assertEqual(saved["server_state"], "connected")
            self.assertEqual(saved["last_transcription"], "")
            self.assertEqual(saved["last_command_id"], "Enable Altitude Freeze")
            self.assertEqual(
                saved["requested_changes"][0]["variable"],
                "MODE_IF.ALT_FRZ_REQ",
            )
            self.assertEqual(saved["requested_changes"][0]["status"], "verified")
            self.assertTrue(saved["requested_changes"][0]["id"])

    def test_change_history_is_bounded(self):
        with tempfile.TemporaryDirectory() as directory:
            status = RuntimeStatus(Path(directory) / "status.json", max_changes=2)
            for value in range(3):
                status.record_change("TEST", value)

            changes = status.snapshot()["requested_changes"]
            self.assertEqual([change["value"] for change in changes], [2, 1])

    def test_windows_replace_lock_is_retried(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "runtime_status.json"
            status = RuntimeStatus(path)
            real_replace = __import__("os").replace
            attempts = 0

            def intermittently_locked(source, destination):
                nonlocal attempts
                attempts += 1
                if attempts < 3:
                    raise PermissionError(5, "Access is denied", str(destination))
                real_replace(source, destination)

            with (
                mock.patch(
                    "Pipeline.runtime_status.os.replace",
                    side_effect=intermittently_locked,
                ),
                mock.patch("Pipeline.runtime_status.time.sleep") as sleep,
            ):
                status.update(server_state="connected")

            self.assertEqual(attempts, 3)
            self.assertEqual(sleep.call_count, 2)
            self.assertEqual(
                json.loads(path.read_text(encoding="utf-8"))["server_state"],
                "connected",
            )
            self.assertEqual(list(path.parent.glob(f".{path.name}.*.tmp")), [])


if __name__ == "__main__":
    unittest.main()
