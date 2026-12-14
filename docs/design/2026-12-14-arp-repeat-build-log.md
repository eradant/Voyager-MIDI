# Arpeggiator + note repeat — build log (v2.8.0, 2026-12-14)

Spec: 2026-12-14-arp-repeat-design.md · Plan: 2026-12-14-arp-repeat-plan.md

## Ledger
```
# SDD ledger — plan: /mnt/user-data/outputs/2026-12-14-arp-repeat-plan.md
Setup: Ruling: no git — snapshots in /tmp/r4_snap/<task>/; BASE = /tmp/r4_snap/base (v2.7.1 as installed).
Pre-flight: T1 Arp/Repeat API → T3 hooks (consistent); T2 press(pitch=) → T3 seq arp callbacks (consistent); T3 state.perform → T4 app (consistent).
Task 1: Ruling: added test_latch_off_while_latched_stops (turning latch off with no keys down stops the arp) — mutation-checked RED — cost: none.
Task 1: complete (snapshot /tmp/r4_snap/task1, tests: t_perform 18/18)
Task 2: complete (snapshot /tmp/r4_snap/task2, tests: t_seq_engine 105/105, t_seq_fw 102/102)
Task 3: Ruling: the arp hooks in at note output (play_keys) rather than in each mode's chord logic — Smart chords, Manual intervals and modifiers all feed it unchanged — cost: none.
Task 3: Ruling: the Logic-clock position uses a new clock_last_ms (ticks_ms of the last tick) for integer interpolation; the free clock rebases every 60 s so its numbers stay small ints — cost: none.
Task 3: Ruling: sequencer helpers stop when the sequencer stops (detected in perf_poll), matching spec "Stop ends it" — cost: none.
Task 3: Ruling: PERF_ALL tuple built once so the per-pass poll allocates nothing — cost: none.
Task 3: complete (snapshot /tmp/r4_snap/task3, tests: t_seq_fw 112/112, t_seq_engine 105/105, t_perform 18/18, t3/t_sched/t_midi 0 FAIL, run.py only known-bad, t_gfx 0 mismatches)
Task 4: Ruling: the app has no separate Settings page, so "Arp & Repeat" is its own panel shown on the Manual, Smart, Drum and Sequencer pages (where you'd use it); dropdowns styled to match the dark theme — cost: cosmetic.
Task 4: complete (snapshot /tmp/r4_snap/task4, tests: webtest_seq/stream/push/lossy PASS, webtest2/3 no errors)
Final review: fresh reviewer (opus). 2 Critical, 5 Important, 7 Minor.
Final: fixed C1 ticks_diff undefined (crash on knob click) — test_real_perf_now_free_clock_arp_plays RED→GREEN, suites t_perform 21/21, t_seq_fw 117/117, t_seq_engine 105/105
Final: fixed C2 latch kept only last key — test_latch_keeps_whole_chord_from_separate_keys RED→GREEN
Final: fixed I3+I4 arp one tick early / off grid after SPP+Continue (now uses logic_pos/logic_tick) — test_real_perf_now_logic_follows_position, test_real_perf_now_after_spp_continue RED→GREEN
Final: fixed I5 stuck note on set_seq channel change — test_set_seq_channel_change_no_stuck_arp_note RED→GREEN
Final: fixed I6 forward clock jump doubled a note — test_arp_forward_jump_lands_on_grid, test_repeat_forward_jump_lands_on_grid RED→GREEN
Final: fixed I7 Stop didn't end the Smart/Manual/Drum arp (spec: "Stop ends it") — sequencer Stop or Logic Stop now ends every arp/repeat — test_logic_stop_ends_latched_main_arp RED→GREEN
Final: Ruling: forward-jump regrid means a main-loop pass delayed by more than one whole step skips that step instead of playing it late — matches spec "no notes doubled" — cost if wrong: an occasional missing note during a very slow screen redraw at 1/32
Final: minor (deferred): backward clock jump stretches the sounding note to the next step (not stuck)
Final: minor (deferred): random pattern makes a big-int each step (small garbage)
Final: minor (deferred): free clock / clock_ticks pass 2**30 after ~1-2 weeks uptime, then allocate per pass
Final: minor (deferred): ARP/RPT header tag hides root name / drum-map tag
Final: minor (deferred): two pads sharing pitch 36/38 in GGD maps cut each other on repeat (balanced, nothing sticks)
Final: minor (deferred): set_perform latch "false" string reads as True (app sends real booleans)
Final: minor (deferred): drum repeat at 1/32 or 1/16T records fewer hits (sequencer stores one hit per sound per step)
```
