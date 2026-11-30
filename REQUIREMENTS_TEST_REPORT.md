# SRS v3.0 Requirements Test Report

Date: 2026-11-30  
Branch/build: `Bradley`, working tree based on `aee265b`  
Environment: Windows 10.0.26300, Python 3.11, local dummy ISSDemoHost  
Evidence index: `Tests/Evidence/manifest.json`

## Result summary

- Pass: 17
- Fail: 11
- Blocked: 22
- Total: 50

`Pass` means the complete stated acceptance procedure was executed and met. `Fail` includes incomplete implementation or incomplete executable acceptance coverage. `Blocked` means the test needs unavailable lab hardware, approved data, clean machines, legal/human review, or the prescribed duration. Component tests are useful evidence but do not override the SRS acceptance procedure.

## Specification results

| Spec / Test / AC | Result | Actual result and evidence |
|---|---|---|
| S6.1 / T6.1 / AC6.1 | Blocked | Noise/STT mechanisms exist, but the approved 200-utterance quiet/70 dB(A), three-run corpus was unavailable. |
| S6.2 / T6.2 / AC6.2 | Pass | Configuration-driven suppression and 200 measured synthetic operations all completed within 50 ms. |
| S6.3 / T6.3 / AC6.3 | Blocked | Wake threshold is 0.5 and only Merlin models are enabled; no calibrated 100-trial and four-hour false-wake campaign. |
| S2.1 / T2.1 / AC2.1 | Fail | Fresh read/write/verify passed unit and DemoHost smoke, but stale-session, confirmation-time and missing-reply acceptance cases were not all executed. |
| S2.2 / T2.2 / AC2.2 | Pass | Equal writes were suppressed and normal-priority “No change” feedback began within 1.0 s. |
| S2.3 / T2.3 / AC2.3 | Pass | The configured readable-state toggle path passed all 40 transitions; missing state configuration blocks rather than guessing. |
| S2.4 / T2.4 / AC2.4 | Blocked | No approved reference-host 3x200 state-read latency campaign. |
| S2.5 / T2.5 / AC2.5 | Pass | Mapping and generated catalogs were reconciled; every malfunction-like command is critical or the audit fails. |
| S2.6 / T2.6 / AC2.6 | Pass | Exact confirm succeeds; reject, timeout and nonmatching confirmation produce zero writes with target/value readback. |
| S2.7 / T2.7 / AC2.7 | Pass | STT confidence is propagated; below-0.60 input is blocked/re-asked and 200 correct above-threshold trials passed. |
| S2.8 / T2.8 / AC2.8 | Pass | 1 s/29 s eligibility, expiry, external conflict and session mismatch were exercised; restores require verification. |
| S2.9 / T2.9 / AC2.9 | Fail | Malformed JSON, missing fields and unresolved variables are blocked; the complete ambiguity/index/alias corpus with spoken-reason evidence was not executed. |
| S2.10 / T2.10 / AC2.10 | Pass | Matching fresh state yields verified success; contradictory state yields failure/unknown and is never replayed. |
| S2.11 / T2.11 / AC2.11 | Pass | Three-action injection stopped after the first unverifiable action; the third action remained unattempted. |
| S1.1 / T1.1 / AC1.1 | Blocked | Deterministic parser supports signs, words, digits, decimals, percent and niner; approved balanced 200-form corpus was unavailable. |
| S1.2 / T1.2 / AC1.2 | Pass | One `{value}` definition resolved all 101 integer percentage values plus fractional examples in `test_parameterized_command`. |
| S1.3 / T1.3 / AC1.3 | Pass | Parameter bounds reject invalid values with the applicable permitted range; valid boundaries remain accepted. |
| S1.4 / T1.4 / AC1.4 | Fail | Reversed ranges are rejected and a valid range loads; nonnumeric and missing-endpoint cases were not all executed against startup activation. |
| S7.1 / T7.1 / AC7.1 | Blocked | Keep-alive is 5 s and I/O timeout 3 s; 20 timed silent/error loss trials were not run. |
| S7.2 / T7.2 / AC7.2 | Blocked | Session recreation is unit-tested and DemoHost handshake works; ten timed host-return trials were not run. |
| S7.3 / T7.3 / AC7.3 | Fail | Reconnect settings are config-driven and cap at 5 s; enabled/disabled/shutdown behavior was not fully acceptance-tested. |
| S7.4 / T7.4 / AC7.4 | Fail | There is no offline queue and undo is session-bound; interrupted confirmation/unacknowledged write replay trials are incomplete. |
| S10.1 / T10.1 / AC10.1 | Fail | `Licenses/merlin.spdx.json` was generated, but models, installer assets, sources, notices and human-reviewed license conclusions are not 100% reconciled. |
| S10.2 / T10.2 / AC10.2 | Blocked | Restrictive/unknown entries require authorized human legal/license disposition. |
| S10.3 / T10.3 / AC10.3 | Blocked | `MAINTAINER_GUIDE.md` covers all six topics; no non-author 60-minute walkthrough was available. |
| S3.1 / T3.1 / AC3.1 | Pass | Requires, excludes and transitions are loaded at startup and enforced with fresh state on the single write path. |
| S3.2 / T3.2 / AC3.2 | Pass | Fifteen violations, five per type, produced rule-specific feedback and zero writes. |
| S3.3 / T3.3 / AC3.3 | Pass | Valid rules activate; unknown references are recorded and remain inactive. |
| S5.1 / T5.1 / AC5.1 | Pass | Fixed and parameterized definitions persist and reload name, type/value/range, index, delay, critical, toggle and state-variable metadata. |
| S5.2 / T5.2 / AC5.2 | Pass | Twenty invalid records plus normalized phrase conflicts were rejected without file changes. |
| S5.3 / T5.3 / AC5.3 | Fail | Cross-file rollback passed one injected second-write failure; failure at every write and between replacements was not exhaustively tested. |
| S5.4 / T5.4 / AC5.4 | Blocked | Generated commands reload without retraining; three representative timed usability testers were unavailable. |
| S8.1 / T8.1 / AC8.1 | Blocked | `installer/merlin.iss` exists; clean approved Windows 10 and 11 profiles and complete staged release assets were unavailable. |
| S8.2 / T8.2 / AC8.2 | Blocked | Installer source includes integrity check and launch entry; clean-install timing/prompt/smoke runs were unavailable. |
| S8.3 / T8.3 / AC8.3 | Fail | Runtime readiness and manifest failures block dispatch/use; installer Python/GPU/denied-write/asset cleanup paths are incomplete. |
| S8.4 / T8.4 / AC8.4 | Blocked | Uninstall source retains ProgramData and removes app files; dual-profile sentinel tests were unavailable. |
| S11.1 / T11.1 / AC11.1 | Blocked | A repeatable aggregation harness exists; three licensed candidates with three quiet/noisy runs were unavailable. |
| S11.2 / T11.2 / AC11.2 | Blocked | Accuracy, nearest-rank p50/p95, RAM/VRAM, mean and sample SD calculations exist; complete retained runs were unavailable. |
| S11.3 / T11.3 / AC11.3 | Blocked | Eligibility/ranking/tie-break code exists; no qualifying measured candidate set or completed human license review. |
| S4.1 / T4.1 / AC4.1 | Fail | Mapping delay validation enforces 0–10 in 0.1 steps and defaults to zero; all invalid load fixtures were not executed. |
| S4.2 / T4.2 / AC4.2 | Blocked | Zero delay schedules no sleep; the required 200-call every-call ≤10 ms timing run was not retained. |
| S4.3 / T4.3 / AC4.3 | Blocked | Delay is now applied before the host write; the required forty timing intervals were not run. |
| SN1 / TN1 / ACN1 | Blocked | No approved reference-hardware 3x200 end-to-end voice-to-verified-host campaign. |
| SN2 / TN2 / ACN2 | Blocked | No four-hour, 12-command/minute workload was run. |
| SN3 / TN3 / ACN3 | Blocked | No one-second RAM/VRAM sampling throughout TN2. |
| SN4 / TN4 / ACN4 | Blocked | Runtime components are local; no disconnected-internet 20-command network-observed run. |
| SN5 / TN5 / ACN5 | Fail | Required file/config readiness disables voice dispatch; live missing-microphone/model recovery and zero-write trials are incomplete. |
| SN6 / TN6 / ACN6 | Pass | Default transcript and LLM log entries were inspected and redacted; status retains command IDs/outcomes without transcript text. |
| SN7 / TN7 / ACN7 | Fail | Atomic nonblocking `CommandMutex` rejects a second acquisition; every entry point and every pipeline stage was not overlap-tested. |
| SN8 / TN8 / ACN8 | Blocked | Size/SHA-256 tamper tests pass; a populated release manifest, installer authenticity evidence and packaged-artifact campaign are unavailable. |

## Executed commands

1. `py -3.11 -m unittest discover -s Tests -p "test_*.py" -v` — 33/33 passed.
2. `py -3.11 Pipeline/test_r2.py` — 6/6 procedural checks passed.
3. `py -3.11 Tests/demohost_smoke.py` — passed against the local dummy ISSDemoHost; 10 variables registered and read/write/verification succeeded.
4. `py -3.11 -m py_compile ...` — all changed Python modules compiled.
5. `py -3.11 Tools/license_scan.py` — SPDX development inventory generated.

## Compliance conclusion

The working tree adds substantial implementation and repeatable acceptance evidence, but the project does **not** yet satisfy SRS v3.0 as a whole. Seventeen specifications pass, eleven still fail because implementation or prescribed coverage is incomplete, and twenty-two are blocked by unavailable acceptance resources. No blocked or partial test is reported as passed.

## Dashboard verification

The Tkinter Control Center now provides Status & History, Settings, and Tutorial tabs. History distinguishes verified, skipped, failed and undone outcomes. Settings validate and atomically save common and advanced `config.json` values with a restart notice. The embedded tutorial covers startup, command use, critical confirmation, undo, settings, generation, troubleshooting and privacy. IOS and DemoHost binaries and protocol behavior were not modified.
