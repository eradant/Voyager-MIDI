# SDD ledger — plan: /mnt/user-data/outputs/2026-12-11-sample-pads-plan.md
Setup: Ruling: no git — snapshots in /tmp/r3_snap/<task>/ stand in for commits; BASE = /tmp/r3_snap/base (v2.6.0 as installed) — cost: none.
Pre-flight:
- T1→T2: voice calls pad_press/pad_release/pad_latch/pad_stop used by hit recording & replay — consistent; T2 adds v_rel_at into pad_next (T1 must keep pad_next as "next voice event") — consistent.
- T1/T2→T3: firmware uses pad_state/pad_sounding/pad_latched/pads_changed/hits_* — consistent.
- T2→T4: hits_used/HITS — consistent.
Task 1: Ruling: removed round-2 pad tests whose behaviour the spec drops (bar rounding/close grace/mid-loop join/pad_set/latched-across-stop/early-chord wrap); rewrote stuck-notes, pool-full, transpose, persistence and v1 tests for voices; kept auto-close, second-arm, arm-while-stopped, undo, transport-during-recording, CPU budget (budget test now latches voices) — cost: none.
Task 1: Ruling: pad_latch on a silent pad starts it (press + latch) — a one-shot shorter than the double-tap gap would otherwise not latch — cost: none.
Task 1: Ruling: pad_press is ignored while the engine isn't playing; the firmware starts the sequencer first (Task 3) — cost: none.
Task 1: Ruling: notes longer than the phrase are trimmed to its end at close/load, so a one-shot never leaves a note sounding past the phrase — cost: none.
Task 1: Ruling: test_v1_pattern_loads_without_moving now hits pad 1 to hear it (pads play on hit) and expects "v": 3.
Task 1: complete (snapshot /tmp/r3_snap/task1, tests: t_seq_engine 83/83; CPU 27.9k/40.0k/73.3k ops/s for 0/4/16 voices; t_seq_fw 6 round-2 pad UI tests fail pending Task 3)
Task 2: Ruling: session hits saved as "pad_hits" (plan said "hits") — "hits" is already the drum key in pattern files; found by test_roundtrip_dict / test_offsets_roundtrip_dict RED — cost: none.
Task 2: Ruling: a hold still in progress when a pass ends keeps its hit so its release is recorded (across the wrap); a drone latched at pass end is frozen as LATCH (later stop doesn't edit it); taps/idle forget their hit — implements spec "drone left latched … covers the rest of the loop" — cost: none.
Task 2: Ruling: hits still held when recording stops or the transport jumps become TAP hits — cost: a long hold cut by Stop replays as a full one-shot.
Task 2: Ruling: CPU budget test uses a full 128-hit pool over a 4-bar session (81k ops/s, budget 90k); the same 128 hits crammed into ONE bar (a retrigger every 32nd note over 16 looping voices) costs ~172k — inherent per-event cost (~500 ops), far beyond realistic play — cost if wrong: timing wobble only in that extreme case.
Task 2: Ruling: added per-track next-note-off tracking (scan only the due track) and a hit cursor (no rescans) — CPU — cost: none.
Task 2: complete (snapshot /tmp/r3_snap/task2, tests: t_seq_engine 97/97; CPU 27.4k/39.6k/73.2k for 0/4/16 voices)
Task 3: Ruling: removed round-2 pad UI tests the spec replaces (hold-pad+▶ clear, momentary/latch-from-off, pad undo on click, own-length popup, old hints); added test_holding_pad_and_tapping_play_does_not_clear (the collision the spec removes) and test_slow_second_tap_restarts_not_latches.
Task 3: Ruling: a double tap's second press and a tap on a drone do nothing on release (only a plain press decides tap vs hold) — cost: none.
Task 3: Ruling: Synth page shows pads/hits on the middle lines and drops the key line there (the key is always on the bottom line); hint lines shortened to fit 10 characters ("pad>clr", ">clr hits") — cosmetic.
Task 3: Ruling: added _mix colour helper for the drone pulse.
Task 3: complete (snapshot /tmp/r3_snap/task3, tests: t_seq_fw 89/89, t_seq_engine 97/97, t3/t_sched/t_midi/t_launch 0 FAIL, run.py only known-bad, t_gfx 0 mismatches)
Task 4: complete (snapshot /tmp/r3_snap/task4, tests: t_seq_fw 90/90, webtest_seq/stream/push/lossy PASS, webtest2/3 no errors)
Final review: fresh reviewer (opus) — 1 Critical, 3 Important, 8 Minor.
Final: fixed C1 session silent after Stop/Play, Logic Start/relocate/cycle (stale next-hit time) — test_session_replays_right_after_stop_start, test_session_replays_every_logic_cycle RED ([], [0,0,0,0]) → GREEN.
Final: fixed I1 double tap across a pass boundary recorded a plain tap — test_double_tap_across_pass_boundary_records_latch RED→GREEN.
Final: fixed I2 pads during a count-in corrupted a pad recording / mistimed voices — pads and pad recording ignored during the count-in bar — test_pads_during_count_in_are_ignored_and_recording_stays_sane RED→GREEN.
Final: fixed I3 CPU in a dense 1-bar session (per-pad sounding counts skip empty silence scans; one combined voice scan) — test_cpu_budget_dense_one_bar_session RED (120.8k) → GREEN (103.8k, guard 110k).
Final: fixed (minor 2, promoted: a drone gets cut) latch over a replayed hold kept the hold's release time — test_latch_over_replayed_gate_keeps_droning RED→GREEN.
Final: fixed (minor 4, promoted: misleading numbers) Synth screen counts cut off at 10 characters — shown as "pads N%" / "hits N%" — test_synth_screen_counts_fit_the_screen RED→GREEN.
Final: fixed (minor 5, promoted: up to ~64 full LED refreshes/s on the device) pad changes mark lights dirty (only when Synth is shown) instead of refreshing at once — test_pad_changes_mark_lights_dirty_not_refresh_now RED→GREEN.
Final: Ruling: CPU — the earlier "far beyond realistic" premise was wrong (8 overdub passes of 16ths on a 1-bar loop fill the pool); after fixes that case is ~104k ops/s vs ~81k spread over 4 bars; guard set at 110k — cost if wrong: timing wobble in very dense 1-bar sessions on the device.
Final: Ruling: double tap on a phrase shorter than the gap restarts it and records TAP + LATCH (reviewer minor 1) — matches what was heard live — cost: none.
Final: Ruling: declined items stand — v2 pads keep their notes (spec), live keys sharing a pitch with pads (pre-existing), Synth key held from selecting + pad tap clears (spec gesture), drone latched in an earlier pass can't record its stop in an overdub (spec "frozen LATCH"), monotonic precision (pre-existing), RAM/throughput need hardware.
Final: minor (deferred): clearing another pad while recording with a key held leaves a stale pool index (held note's length runs to close).
Final: minor (deferred): hit pass numbers wrap at 255; undo after 255 passes in one session could also remove loaded hits.
Final: minor (deferred): a saved file with a "still held" hit end is accepted (never replays until settled).
Final: minor (deferred): disarming while holding a pad records the hold as a tap.
Final: complete (snapshot /tmp/r3_snap/final; t_seq_engine 103/103, t_seq_fw 92/92, run.py only known-bad, t3/t_sched/t_midi/t_launch/t_gfx clean, web tests PASS)
