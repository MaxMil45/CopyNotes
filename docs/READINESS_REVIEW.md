# Critical review · 30 December 2026

`notes.txt` is rewritten about 3 seconds **after a change** (not every 3 seconds). Current local test suite: **24 tests**.

- **ADD:** None until the `notes.txt` default decision is made. (Constraint: keep the app strictly event-driven with no background polling timers.)
- **CUT:** None until the owner decides on `notes.txt` and packaging.
- **Real-world run:** Clean-profile Windows verification for the launcher, Startup shortcut, hotkey conflict recovery, old-DB upgrade, and simulated-paste fallback using synthetic clips.
- **Owner decision:** Whether live `notes.txt` export stays on by default or becomes opt-in/on-demand, and whether to package a standalone binary vs. keep it as a Python script.

## Readiness review · 30 December 2026

**7/10** across core usefulness (2.5/3), reliability evidence (2/3), ease of use (1.5/2) and release readiness (1/2).

Pause and retention controls help manage clipboard history. A locked text export can still contain clips the user has deleted.

- [x] Show a persistent warning when `notes.txt` is out of date. Retry with a capped delay and offer Retry now. Always regenerate from the current database after a failure.
- [x] Lock the export in a temporary profile, expire a clip, then unlock without copying again. Check that the expired text disappears, pinned clips survive and the warning clears only after a successful write.

## What would earn 10/10

Deleted or expired clips disappear from the text export as soon as it becomes writable, without another copy.

- [x] **Core usefulness (3 points)** — Keep the database authoritative. On failed replacement leave the export pending, remove temporary output where possible and prevent the Open notes action from showing stale text.
- [x] **Reliability evidence (3 points)** — Simulate repeated failures, manual retry, unlock after expiry and closing while locked. Check only one retry is pending, delays stop growing at a minute and a restart catches up from the database.
- [ ] **Ease of use (2 points)** — Keep a separate warning and keyboard-accessible Retry now action visible while saving or pausing. Remove them after success. Verify normal status messages cannot hide the warning.
- [ ] **Release readiness (2 points)** — Exercise the launcher in a clean Windows profile with sample data. Check formatted paste, shortcut conflicts, startup and recovery from an old database. Automate the isolated tests and refresh screenshots using invented clips.

Local progress (30 December 2026) - Automatic retry, the warning, manual retry and stale-file protection are implemented. All 21 tests passed on Windows with Python 3.13.5, including a real file lock in a temporary folder and simulated expiry. A clean-profile launcher and visual check remain open.

Reassess from 7/10 against the four categories above. Keep credit for existing evidence. For each completed check, record the build, environment, expected and observed result, and a link to the test or anonymised notes. Reserve full marks for demonstrated results with no unresolved critical failures in the supported workflow.
