# AEGIS Studio

**Experimental native Android QA laboratory (v0.1).** Real ADB execution, local durable evidence and a native desktop workbench. Not an Android app itself, and not a release certification system.

## Quick start (Windows / Linux)

1. Install Python 3.11 and Android Studio or Android SDK Platform-Tools + Build-Tools. Set ANDROID_HOME or put adb and aapt on PATH.
2. Clone this repository and check out feat/engine-foundation while the initial PR is under review.
3. In the repository directory: `python -m venv .venv`, activate the environment (Windows PowerShell: `.venv\Scripts\Activate.ps1`; Linux: `source .venv/bin/activate`), then `python -m pip install ".[desktop]"`.
4. Launch `aegis-studio`. Start a dedicated disposable emulator (or connect an authorized dedicated test phone for smoke only). Discover devices in Device Lab. Run Builder accepts an installed package or a standalone APK for fresh install. Explicitly authorize and run a campaign.
5. Inspect real recorded observations in Evidence Theater. Reports and captures stay in ~/.aegis. Use synthetic accounts only.

CLI:
```bash
aegis devices
aegis inspect example.apk
aegis run --serial emulator-5554 --package com.example.app --apk example.apk --steps 5 --authorized-test-device
aegis runs
aegis report RUN_ID
```

An interrupted process leaves a locked active run. Only once you have independently confirmed its worker stopped and reset the test device, use `aegis recover RUN_ID --confirm-worker-stopped`.

## Build and verification

`python -m unittest discover -s tests -v` exercises core contracts with a fake transport; desktop smoke checks require the desktop extra. CI builds unsigned standalone desktop directories, not signed installers. Install the Android SDK separately. No unknown APKs on personal devices. See [engineering constraints](docs/ENGINEERING.md) and the [continuation acceptance record](docs/CONTINUATION.md).

The native workspaces are native and use real local data. Advanced visual/performance/security oracles, cloud/device-farm adapters, AI, automatic repairs and comparative benchmarking are not implemented yet. No invented readiness percentages. No guarantee of complete coverage.

Use `--expected-text "Ready"` to assert exact UI text at the final requested observation (not a business-logic guarantee). `aegis bundle RUN_ID evidence.zip` exports a hash-verifiable report plus evidence. Review private data before sharing. Windows setup, when built successfully, is available as an unsigned Actions artifact. Build a local standalone desktop directory after installing `.[desktop,package]`.

```sh
python -m PyInstaller --noconfirm --onedir --windowed --name AEGIS-Studio --add-data aegis/assets:aegis/assets desktop_entry.py
```

Run `aegis doctor` to locate Android SDK executables. Ctrl+K opens native workspace search. Common Android Studio SDK installation paths are recognized automatically.

Use `--diagnostics` to collect actual HWUI frame history, memory PSS and heuristic accessibility screening. Availability is reported per collector; emulator metrics cannot certify hardware performance.

The alpha now exposes 15 native workspaces. Visual Atelier compares same-size real captured screenshots, Motion Microscope shows optional observed frame history, Reproduction Studio exports manual action plans, Repair Review inspects local Git changes without modifying them, and Rulebook stores local draft/reviewed guidance. Full autonomous replay, AI repair and release certification remain unavailable.

### Guarded replay
`aegis replay RUN_ID --serial emulator-5554 --apk example.apk --authorized-test-device` replays local, integrity-checked recorded taps on a dedicated emulator with the same APK digest, API and build fingerprint. Reset the emulator yourself; the package must be absent. Replay stops on selector or state divergence. It does not reset backend state or claim atomic equivalence.

Lifecycle scenarios: `--scenario background_resume` and `--scenario process_restart` interrupt the app after the first tap on a dedicated emulator. The `matrix` CLI accepts a JSON array of 2–6 branches with distinct serials, scenario, and expected_text. Each requires a fresh install and the same APK digest. This is independent branching, not snapshot-fork equivalence. The UI offers single-branch configuration and guarded replay.

Static security screening: `aegis audit-apk example.apk` inspects APK inventory, explicit manifest attributes and signature verification. The Release Cockpit exposes the same read-only audit. No security certification. CI builds clean, wrong-increment and intentional-crash fixtures; `aegis benchmark cases.json` scores adjudicated known-defect outcomes without hiding unknown cases.

Exploration supports seeded and cross-state novelty strategies, plus an explicitly selected local Ollama advisory mode. No raw UI text, screenshots or logs are sent to the model. The loopback response is restricted to an eligible action index; invalid/unavailable responses fall back to novelty. Actual inference quality requires a separately installed model; no cloud key or automatic execution of model-provided commands. `aegis verify-bundle evidence.zip` checks portable evidence offline (integrity, not authorship).

New campaigns record an event hash chain and use host/user-level advisory device locks across separate workspaces. Offline verification rejects inconsistent new chains. Legacy runs are explicitly unsealed. Neither hashes nor advisory locks provide OS-level isolation or publisher authenticity.

Repair review: `aegis check-patch REPO PATCH` checks text patch applicability without applying it. `aegis verify-repair FAILURE_RUN --serial emulator-5554 --apk corrected.apk --authorized-test-device` independently tests a different candidate APK against an original explicit-contract failure on a matched route. The package must be absent and the emulator build must match. A verified result applies only to that contract, not all regressions.

The desktop supports synchronized run selection, event-sequence playback, graph navigation and changed-pixel masks. This is a functional native workspace, not a pixel-exact copy of the earlier cinematic concept.

Authored flows: `aegis run --serial emulator-5554 --package com.aegis.fixture --apk fixture.apk --flow fixtures/android/increment-flow.json --authorized-test-device`. The JSON format supports initial text and up to 25 uniquely matched tap selectors, with explicit text checks at each step. A violated contract stops the flow; ambiguous selectors stop inconclusively. No arbitrary shell steps. Run Builder can load the same manifest.

External integrations: `aegis import-junit report.xml` imports Gradle/AndroidX-style JUnit cases without treating imported assertions as verified device evidence. `aegis trace --serial emulator-5554 --package com.example.app --authorized-test-device` records a bounded five-second Android Perfetto trace with the target foreground; `aegis export-trace RUN_ID trace.perfetto-trace` exports the raw trace for the official Perfetto viewer. The desktop exposes both. System traces may contain other process names; use a synthetic test environment.

Checkpoint campaigns (experimental): `aegis snapshot-campaign --serial emulator-5554 --apk fixture.apk --branches fixtures/android/snapshot-branches.json --authorize-destructive-avd-restore`. **Only use disposable AVDs**: loading a checkpoint replaces guest data and settings. The target must initially be absent. One checkpoint is restored before every branch and after the last branch; the named checkpoint is then deleted. A failure halts branching and retains recovery details in the local snapshot-campaigns directory. Manually inspect/reset the disposable AVD before reuse. External backend state is not isolated.

Visual baseline revisions: approve a specific capture from an observed, sealed APK run with `aegis approve-baseline NAME RUN --step 0 --threshold 0.1 --approve`; compare with `aegis compare-baseline NAME 1 CANDIDATE_RUN --step 0`. These commands require the desktop extra for image processing. Visual Atelier also exposes approval and comparison. Same package, step and device build required; changed pixels include dynamic content. Snapshot campaigns can be launched from Run Builder using a branch JSON manifest and explicit destructive-restore consent.

A checkpoint operation quarantines the device across AEGIS workspaces until a confirmed successful final restore, or until you manually reset the disposable AVD and explicitly acknowledge with `aegis recover-checkpoint --serial emulator-5554 --confirm-manual-reset` in the original workspace. Recover any unfinished run first. This is advisory and does not control other ADB clients.

### Release review

Select a recorded campaign in Release Cockpit to see candidate integrity, recorded functional checks, and outstanding qualification. Gate evidence opens the corresponding ledger event. Local exception records are scoped to the run, APK, policy and expiry, and leave gate outcomes intact.

```sh
aegis --data ./evidence release RUN_ID --export assessment.json
```

The command exits with code 2 when required gates are unresolved or have failed. The assessment and its exceptions are local evidence records.
