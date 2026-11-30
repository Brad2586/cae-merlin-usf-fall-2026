# SRS v3.0 Requirements Test Report

Date: 2026-11-30  
Branch/build: `Bradley`, working tree based on `aee265b`  
Environment: Windows 10.0.26300, Python 3.11, local dummy ISSDemoHost  
Evidence index: `Tests/Evidence/manifest.json`

## Result summary

- Pass: 1
- Fail: 27
- Blocked: 22
- Total: 50

`Pass` means the complete stated acceptance procedure was executed and met. `Fail` includes incomplete implementation or incomplete executable acceptance coverage. `Blocked` means the test needs unavailable lab hardware, approved data, clean machines, legal/human review, or the prescribed duration. Component tests are useful evidence but do not override the SRS acceptance procedure.

## Specification results

| Spec / Test / AC | Result | Actual result and evidence |
|---|---|---|
| S6.1 / T6.1 / AC6.1 | Blocked | Noise/STT mechanisms exist, but the approved 200-utterance quiet/70 dB(A), three-run corpus was unavailable. |
| S6.2 / T6.2 / AC6.2 | Fail | Configurable gate/high-pass component tests pass; no 200-utterance proof that every suppression operation is at most 50 ms. |
| S6.3 / T6.3 / AC6.3 | Blocked | Wake threshold is 0.5 and only Merlin models are enabled; no calibrated 100-trial and four-hour false-wake campaign. |
| S2.1 / T2.1 / AC2.1 | Fail | Fresh read/write/verify passed unit and DemoHost smoke, but stale-session, confirmation-time and missing-reply acceptance cases were not all executed. |
| S2.2 / T2.2 / AC2.2 | Fail | Equal writes are suppressed; feedback text/timestamp does not yet prove spoken “no change” begins within 1.0 s in every case. |
| S2.3 / T2.3 / AC2.3 | Fail | Array state comparison works, but malfunction toggle mappings do not yet consistently use the configured independent `state_variable` across the full 40-trial matrix. |
| S2.4 / T2.4 / AC2.4 | Blocked | No approved reference-host 3x200 state-read latency campaign. |
| S2.5 / T2.5 / AC2.5 | Fail | Mapping names infer critical status and generator supports the flag; a complete catalog/generated-command classification reconciliation is absent. |
| S2.6 / T2.6 / AC2.6 | Fail | Mapped critical commands require confirm; reject/expire/wrong-index/unsolicited confirmation cases are incomplete. |
| S2.7 / T2.7 / AC2.7 | Fail | The 0.60 gate is implemented for supplied intent confidence, but STT/NLU score propagation and the 200-correct-command rejection campaign are incomplete. |
| S2.8 / T2.8 / AC2.8 | Fail | Depth-one, 30-second, session/external-state-safe undo exists; required 1 s/29 s/expiry/disconnect/toggle timing cases are incomplete. |
| S2.9 / T2.9 / AC2.9 | Fail | Malformed JSON, missing fields and unresolved variables are blocked; the complete ambiguity/index/alias corpus with spoken-reason evidence was not executed. |
| S2.10 / T2.10 / AC2.10 | Fail | Fresh matching state is required after writes and DemoHost verification passed; ack/no-ack/contradiction/timeout outcome-state matrix is incomplete. |
| S2.11 / T2.11 / AC2.11 | Fail | Action iteration stops on first failure; all-action and every-position failure/unknown trace trials are incomplete. |
| S1.1 / T1.1 / AC1.1 | Blocked | Deterministic parser supports signs, words, digits, decimals, percent and niner; approved balanced 200-form corpus was unavailable. |
| S1.2 / T1.2 / AC1.2 | Pass | One `{value}` definition resolved all 101 integer percentage values plus fractional examples in `test_parameterized_command`. |
| S1.3 / T1.3 / AC1.3 | Fail | Bounds block invalid template values, but every invalid case does not yet speak the applicable range/type/unit reason. |
| S1.4 / T1.4 / AC1.4 | Fail | Reversed ranges are rejected and a valid range loads; nonnumeric and missing-endpoint cases were not all executed against startup activation. |
| S7.1 / T7.1 / AC7.1 | Blocked | Keep-alive is 5 s and I/O timeout 3 s; 20 timed silent/error loss trials were not run. |
| S7.2 / T7.2 / AC7.2 | Blocked | Session recreation is unit-tested and DemoHost handshake works; ten timed host-return trials were not run. |
| S7.3 / T7.3 / AC7.3 | Fail | Reconnect settings are config-driven and cap at 5 s; enabled/disabled/shutdown behavior was not fully acceptance-tested. |
| S7.4 / T7.4 / AC7.4 | Fail | There is no offline queue and undo is session-bound; interrupted confirmation/unacknowledged write replay trials are incomplete. |
| S10.1 / T10.1 / AC10.1 | Fail | `Licenses/merlin.spdx.json` was generated, but models, installer assets, sources, notices and human-reviewed license conclusions are not 100% reconciled. |
| S10.2 / T10.2 / AC10.2 | Blocked | Restrictive/unknown entries require authorized human legal/license disposition. |
| S10.3 / T10.3 / AC10.3 | Blocked | `MAINTAINER_GUIDE.md` covers all six topics; no non-author 60-minute walkthrough was available. |
| S3.1 / T3.1 / AC3.1 | Fail | Requires/excludes/transitions unit cases pass, but the condition engine is not yet wired into every runtime write path. |
| S3.2 / T3.2 / AC3.2 | Fail | Rule-specific reasons are produced by the engine; 15 violating runtime cases with zero-write traces were not executed. |
| S3.3 / T3.3 / AC3.3 | Fail | Unknown references are rejected by the loader; runtime startup integration and active/inactive evidence are incomplete. |
| S5.1 / T5.1 / AC5.1 | Fail | Generator API captures range, delay, critical, toggle and state variable; these fields are not yet persisted to every required XML/JSON target and reloaded end-to-end. |
| S5.2 / T5.2 / AC5.2 | Fail | Normalized conflicts and invalid fields are rejected without writes; the required 20-record invalid corpus was not executed. |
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
| SN6 / TN6 / ACN6 | Fail | Default logs redact transcript/LLM text and status omits transcript text; full valid/invalid/failure/restart filesystem inspection was not executed. |
| SN7 / TN7 / ACN7 | Fail | Atomic nonblocking `CommandMutex` rejects a second acquisition; every entry point and every pipeline stage was not overlap-tested. |
| SN8 / TN8 / ACN8 | Blocked | Size/SHA-256 tamper tests pass; a populated release manifest, installer authenticity evidence and packaged-artifact campaign are unavailable. |

## Executed commands

1. `py -3.11 -m unittest discover -s Tests -p "test_*.py" -v` — 20/20 passed.
2. `py -3.11 Pipeline/test_r2.py` — 6/6 procedural checks passed.
3. `py -3.11 Tests/demohost_smoke.py` — passed against the local dummy ISSDemoHost; 10 variables registered and read/write/verification succeeded.
4. `py -3.11 -m py_compile ...` — all changed Python modules compiled.
5. `py -3.11 Tools/license_scan.py` — SPDX development inventory generated.

## Compliance conclusion

The working tree adds substantial implementation and repeatable component evidence, but the project does **not** yet satisfy SRS v3.0 as a whole. S1.2 passed its complete automated acceptance fixture. Twenty-seven specifications still fail because implementation or prescribed coverage is incomplete, and twenty-two are blocked by unavailable acceptance resources. No blocked or partial test is reported as passed.
