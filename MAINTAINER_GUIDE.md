# Merlin Maintainer Guide

## 1. Installation
Use Python 3.11.9 for development. Install the pinned project dependencies, stage local GGUF, Whisper, wake-word and Piper assets at the paths in `config/paths.json`, then start the CAE DemoHost. Release installations are built from `installer/merlin.iss`; the release build must populate and embed `installer/release-manifest.json`.

## 2. Startup and configuration
Start `Pipeline/main.py`. Tune audio, reconnect, safety and privacy behavior in `config/config.json`; do not change source for site-specific settings. A readiness fault disables voice dispatch and is shown in `Logs/runtime_status.json`.

## 3. Command use
Say “Merlin,” followed by a configured phrase. Critical malfunction, failure, fire and emergency commands require an explicit “confirm” reply within five seconds. “Cancel” or “undo” restores only the most recent eligible verified change within 30 seconds. Disconnected, ambiguous, low-confidence and out-of-range commands do not write to the host.

## 4. Command generation
Run `python Tools/command_generator.py` and provide the command, host variable, type/value or range, phrase, index, delay and safety fields. Parameterized phrases contain `{value}`. The generator validates normalized phrase conflicts and commits affected files as one rollback-protected transaction. Restart Merlin to reload definitions; model retraining is not required.

## 5. Connection troubleshooting
Confirm the DemoHost endpoint, then inspect `[COMMUNICATION]` events and `server_state` in `Logs/runtime_status.json`. Merlin retries at 1, 2, 4 and then 5-second intervals. It recreates the update page after reconnect and never replays interrupted commands. Restart the host before Merlin if the initial handshake cannot complete.

## 6. License and update maintenance
Run `python Tools/license_scan.py` and have an authorized human review every `human-review-required` entry in `Licenses/merlin.spdx.json`. Record replacement or permission evidence for restrictive/unknown terms. Before release, generate the artifact manifest with `Tools/artifact_integrity.py` support, embed it in the installer, verify byte lengths and SHA-256 values, and retain publisher-authentication evidence. Never distribute CAE executables, recordings, documents or credentials in this repository.
