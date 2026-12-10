# AEGIS architecture / implementation contract

The approved visual direction is obsidian, violet and cyan, with cinematic launchpad typography and a distinct precision investigation workspace. This first branch uses native Qt rather than provisional Tauri/Rust to minimize the unverified toolchain; execution and UI remain separated. No demo metrics in live views.

## Phase 1: local execution foundation
- Typed ADB adapter, fresh APK installation after SDK package inspection, explicit authorization.
- SQLite WAL ledger, per-device active-run constraint, content-addressed observations, append-only events, explicit terminal states.
- Seeded bounded exploration over visible actionable target nodes. Observation and coverage are not semantic pass verdicts.
- Native Qt desktop, CLI, device discovery, run builder, history, evidence inspector, report export.
- Tests distinguish fake transport tests from actual emulator integration.
- No personal devices for automated taps; no unknown APKs outside an isolated lab. Device/network isolation is an operator prerequisite, not enforced by this pilot.

## Later release gates (not implemented)
1. Isolated emulator lifecycle and snapshot/reset, worker fencing and process supervision, immutable APK staging, disk quotas, privacy review and signed exports.
2. Kotlin instrumentation, authored contracts, property and metamorphic testing, reusable regression sequences.
3. Perfetto/Macrobenchmark/JankStats, screenshots and baseline review, accessibility and security adapters.
4. Multi-device provider adapters, fault injection, mutation benchmarks and independently validated repair.
5. Complete workspace-specific UI mockups, adaptive native design system, keyboard and screen-reader evaluation, signed installers and updater.
6. Hidden holdout comparative benchmarks with equal time/cost and independent adjudication.

## Research and integrations
- ADB: https://developer.android.com/tools/adb
- Qt native desktop: https://doc.qt.io/qtforpython-6/
- Android emulator CI: https://github.com/ReactiveCircus/android-emulator-runner
- Fastbot: https://github.com/bytedance/Fastbot_Android
- Kea2: https://github.com/ecnusse/Kea2
- AndroidWorld: https://github.com/google-research/android_world
- Perfetto: https://perfetto.dev/docs/data-sources/frametimeline
- MASVS: https://github.com/OWASP/masvs
- Playwright trace viewer interaction reference: https://playwright.dev/docs/trace-viewer

## Known limitations
APK-only observation may miss protected surfaces, WebView/custom rendering semantics, native crashes, ANRs and silent logic defects. Captures can contain sensitive data: use synthetic accounts and keep them local. ADB itself is privileged and this build is not a security sandbox. Cancellation occurs between bounded operations; install can take up to 180 seconds. A stopped worker leaves a durable active record; explicit CLI recovery requires operator confirmation. No arbitrary command execution or automatic updates to existing packages. No release certification.

### First explicit oracle
The final requested observation supports an exact visible-text assertion; absence from a successfully observed target hierarchy is a contract failure. Unreached steps are not run. This is not equivalent to semantic application correctness. Portable local ZIP evidence exports bind each artifact by SHA-256. Native Contract Studio and Defect Inbox expose recorded outcomes, and queued Qt worker signals are handled by UI-owned slots.

### Read-only diagnostics
Optional Android dumpsys HWUI framestats and memory PSS collectors preserve raw output and distinguish unavailable data. Frame history may contain prior activity; it is not a controlled performance benchmark or presentation FPS. Accessibility screening uses observed XML labels and density-adjusted bounds, not actual accessibility focus behavior or guaranteed touch regions. These are heuristic findings, not release blockers. A 250 MiB capture budget and 20-minute soft observation-loop budget stop unbounded campaigns (individual ADB calls retain their own timeouts). Official reference: https://developer.android.com/tools/dumpsys and https://developer.android.com/guide/topics/ui/accessibility/apps.

### Investigation workspaces
The 15 native workspaces now include same-size exact screenshot comparison, collected HWUI frame history, manual reproduction plan export, read-only trusted local Git diff review, persistent draft/reviewed rule versions and local storage settings. Screenshot evidence is bracketed by matching hierarchies and target foreground checks; this reduces startup inconsistencies but is not atomic capture. Reproduction is manual, repair is read-only, rule reviews are not automated policy. No fake visual or performance findings.

### Static security and initial benchmark
Use Android SDK apksigner (https://developer.android.com/tools/apksigner) and manifest inspection aligned with OWASP MASTG (https://mas.owasp.org/MASTG/techniques/android/MASTG-TECH-0150/). Only explicit attributes are interpreted; defaults, runtime data handling, network and authorization remain unverified. Seeded logic and crash APKs are owned fixtures for controlled known-defect tests. The benchmark reports counts, uncertainty and unknowns; not competitor superiority or blind-discovery recall.

### Reliability hardening
A per-host/per-user advisory file lock serializes AEGIS device ownership across workspaces and releases on worker process exit. Other ADB clients and OS users are not controlled. SQLite report reads use a consistent snapshot; new event sequences carry SHA-256 predecessor seals. Legacy sequences remain unsealed. This detects accidental modification but is not a signature or defense against an attacker who can rewrite both the ledger and hashes. Interrupted runs still require explicit recovery; no implicit device reset.

### Independent candidate verification
Patch applicability and binary verification are separate. The trusted local repository review never modifies files or invokes app build scripts. Candidate verification demands a different digest, matching package/device, verified source evidence and explicit failing contract, then executes the matched interaction route and reevaluates the contract. The CI seeded logic defect is paired with a corrected APK; no autonomous patch generation or automatic merge.

### External tooling
Perfetto capture uses the Android SDK bridge and the built-in Perfetto CLI (https://perfetto.dev/docs/reference/perfetto-cli); raw bytes are stored as evidence and can be opened in an external trace viewer. It is not an interpreted FrameTimeline or Macrobenchmark suite. JUnit imports preserve per-case outcomes and source digest but are separate, untrusted external evidence; no release promotion based on imported counts alone.

### Sequential checkpoint branching
Uses the documented Android emulator console (https://developer.android.com/studio/run/emulator-console) and AVD snapshots (https://developer.android.com/studio/run/emulator-snapshots). Holds the same host lock across snapshot operations and branch runs. Journals progress via atomic replace, requires an initially absent target, verifies restored API/fingerprint and absence before each branch, and stops on any restore error. Same-AVD guest restoration is not distributed snapshot isolation, network isolation, or external-service rollback. A separate CI job exercises actual snapshots; support depends on emulator version and graphics configuration.

### Versioned visual contracts
Human-approved baseline revisions and candidate comparison records persist in SQLite. A source must have intact evidence, a sealed event chain and a known APK digest. Comparisons require the same package, step and device API/model/fingerprint and image dimensions. Exact pixel changes beyond the approved threshold require review; no semantic UI correctness claim. Mask evidence remains content-addressed. Cross-build dynamic text and status bar changes can legitimately trigger review.
