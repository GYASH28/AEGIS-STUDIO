# Design direction — cinematic precision

Selected references: the dark violet/cyan cinematic Launchpad and the dense precision Evidence Theater. Separate compositions; shared visual system. The current native Qt pilot is an initial interpretation, not a pixel-exact reproduction of both references. No fake evidence or aggregate readiness score.

## Rules
- Obsidian #0c1020; raised graphite #141a2b; violet #7149e8; cyan #6be0cf; text #e8eafa; muted #a4abc5.
- Launchpad: expressive serif title, atmospheric line art, calm summary of actual recorded campaigns, quick access to run creation and review.
- Evidence Theater: persistent selection, resizable native panels, timeline/phone/inspector. The selected event determines what can be shown; missing evidence is explicit.
- Live Laboratory: actual screenshot observations, event stream, cancellation; no fake live animation.
- Application Universe: observed state list initially; graphical exploration and state clustering are later milestones.
- Release Cockpit: no release approval unless the necessary evidence exists. Unverified gates stay unverified.
- Remaining eight workspaces (Visual Atelier, Motion Microscope, Contract Studio, Defect Inbox, Reproduction Studio, Repair Review, Rulebook, Settings) require separate mockups and validated functionality, not disabled decorative controls.

## QA gates
Evaluate against the approved references at 1440x900 and 1920x1080; keyboard-only workflow, resize and focus tests, screen reader and high-contrast checks, sustained event-stream performance. These visual/usability checks have not yet been performed.

Iteration 2 replaces the generic launchpad with an original layered landscape, asymmetric real-data composition and an unverified release dossier. Evidence Theater uses a journey index, replay viewport, inspector and horizontal event timeline; Application Universe includes a graphical observed-state map and equivalent text list. Ctrl+K opens real workspace search. CI captures both empty state and real fixture-backed native views. No reference screenshot is used as a static UI background.

Iteration 3: real run-history strip, resize-aware device viewport and a three-way screenshot comparison with exact changed-pixel mask. The mask is not an aesthetic judgment. Screenshot baselines are not yet approved/versioned across builds.

Iteration 4: split-view campaign composer, global campaign context, keyboard activation of observed paths, event playback and scrubbing, graph pan/zoom/fit. Playback is recorded event sequence, not continuous video. UI verification exercises selection and playback controls.

## Reference fidelity pass — Launchpad
The selected 1672 × 941 cinematic mockup is the layout target: 238 px navigation rail, compact top toolbar, uninterrupted atmospheric header, three feature shortcuts, project/metric strip, side-by-side charts, compact recent-run table, and a full-height release cockpit with a readiness ring, gates, evidence shortcuts and device inventory. The included landscape artwork sits behind the native controls. Metrics come from the local ledger, and release gates remain unverified when required evidence is absent. Desktop CI captures at 1672, 1440 and 1120 widths. At the minimum window, the release cockpit follows the project column in a vertical layout.

Evidence Theater presents a selectable observed state graph, captured device replay, an inspector with recorded comparison frames, and a multi-track ledger timeline. Nearby timeline events can be selected in turn by clicking their marker or navigated individually through the keyboard-accessible event list. The other workspaces retain their existing native compositions.
