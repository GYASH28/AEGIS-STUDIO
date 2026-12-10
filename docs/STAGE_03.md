# Stage 03: checkpoint campaigns and cross-build verification

## Changes
- Fix authored fixture selector with a stable Android resource ID, without relaxing exact selector safety.
- Sequential disposable AVD snapshot branching with local progress journal and restoration preflight.
- Approved screenshot baselines, revision history and recorded comparison outcomes.
- Android API 29/32/35 compatibility smoke lane with actual APK install and multi-step contracts.

## Acceptance criteria
- Core and native UI jobs pass on Windows and Linux.
- Previous full Android fixture lane passes, including Perfetto.
- Checkpoint branch job proves package absence after restore and matching verdicts across scenarios.
- Compatibility lane reports outcomes for each Android API independently.
- Visual comparison tests demonstrate revision preservation, exact mismatch detection and incompatible-device rejection.

## Boundaries
Snapshot restore overwrites the disposable guest's state. No host/network/backend isolation; no parallel checkpoint clones. Recovery is currently operator-led. Visual baselines use exact pixels including dynamic content, not perceptual design assessment. Google emulator coverage is not physical OEM compatibility. No production certification, autonomous repair generation or competitive superiority claims.

Cross-workspace quarantine is enforced by the host/user advisory device lock while checkpoint state is uncertain. Recovery requires operator confirmation, matching original journal and verified target absence. It cannot prove all guest state was reset or prevent outside ADB clients from acting.
