# SDD ledger — plan: /mnt/user-data/outputs/2026-12-11-sequencer-pads-plan.md
Setup: Ruling: no git repo (CircuitPython drive + plain folders) — snapshots in /tmp/r2_snap/<task>/ stand in for commits; BASE = /tmp/r2_snap/base — cost if wrong: none, snapshots are full copies.
Pre-flight:
- T1→T2: subpos/set_offset/offset — consistent.
- T1→T3: sounding/off_at + stealing; T1 sounding sized 24 for Synth — consistent.
- T3→T4: pad pitches stored root-relative (T4 changes pad storage) — Ruling: T3 stores pitch−transpose from the start (transpose=0 until T4 wires it) so T4 only adds set_transpose/fold/v2 — cost: none.
- T3/T4→T5: pad API + seq_root_changed — consistent.
- T1→T6: subpos used by redraw gate — consistent.
Task 1: Ruling: clock_tick() itself fires everything due at the tick's start; poll() only adds what falls between ticks — keeps all 29 old clock-only tests meaningful without changing their helper — cost if wrong: none (same timing either way).
Task 1: Ruling: all three tracks get 24 sounding slots (plan said Drums/Bass 16, Synth 24) — simpler indexing for +96 bytes — cost: 96 bytes RAM.
Task 1: Ruling: added _next_off (earliest pending note-off) so the per-sub-step off scan only runs when a note-off is due — the plan's per-sub-step loop would cost ~1500 ops/tick on the RP2040 — cost if wrong: none, it's a lower bound (extra scans at worst).
Task 1: Ruling: fixed a v2.5.4 regression found by run.py (stuck app froze serial_send ~1 s per message): start-of-message budget ~0.2 s, then drop at once until the app reads again; mid-message still waits ~1 s — test_stuck_app_drops_quickly_then_at_once RED on base (501, 10020) → GREEN — cost if wrong: a very slow app (>0.2 s stall between messages) loses a message, which the v2.5.4 sync self-check re-requests.
Task 1: Ruling: run.py fixture moved to /tmp/harness/fixture_layers (yesterday's staging of real layer files changed the shared uploads folder the test read) — test-only.
Task 1: complete (snapshot /tmp/r2_snap/task1, tests: t_seq_engine 38/38, t_seq_fw 55/55, run.py all PASS but known-bad 'smart B chord label', t3/t_sched/t_midi/t_launch PASS)
Task 2: Ruling: the press time is the engine's last played position (subpos), i.e. up to one main-loop pass behind the key — within the design's stated floor (key scan + loop jitter) — cost if wrong: a few ms of lateness in recordings; fix would be passing ticks_ms into press.
Task 2: complete (snapshot /tmp/r2_snap/task2, tests: t_seq_engine 45/45, t_seq_fw 55/55, t3/t_sched/t_midi/t_launch 0 FAIL)
Task 3: Ruling: pad_momentary() not in the engine — latch vs momentary is purely a key-timing decision, so the firmware owns it (Task 5) — cost: none.
Task 3: Ruling: undo for pads is a separate pad_undo() (plan said undo() on Synth) — the firmware knows the selected track and calls the right one — cost: none.
Task 3: Ruling: a "stop" tap up to 1/8 bar after a bar line ends the pad at that bar line (CLOSE_GRACE=192); notes played in that grace wrap to the pad's start — looper-pedal forgiveness for a slightly late tap — cost if wrong: a deliberate 2-bar-and-a-bit take becomes 2 bars.
Task 3: Ruling: early first note (≤48 sub before a bar line) anchors to that bar; at close, every start is wrapped into the pad and the slice re-sorted in place — keeps the early chord's feel — cost: none.
Task 3: Ruling: pool stealing takes the pad note that ends soonest (plan: "oldest") — needs no extra age array — cost if wrong: a different note of a dense stack gets cut.
Task 3: Ruling: Synth Track is kind "pads" with no grid storage (frees 1 KB); clear(SYNTH) clears every pad; old Synth step-entry and grid tests moved to Bass, timeout tests use a Bass note — design removes the Synth grid — cost: none.
Task 3: Ruling: added _pads_resync on every transport reset (start/continue/join/count-in end) — found a gap: pads skipped notes after Logic relocated — test_pad_plays_right_after_logic_continues_mid_loop RED→GREEN.
Task 3: complete (snapshot /tmp/r2_snap/task3, tests: t_seq_engine 64/64, t_seq_fw 55/55, t3/t_sched/t_midi/t_launch 0 FAIL; pattern RAM 5.0 KB incl. 2.5 KB pads)
Task 4: Ruling: engine helper stored(pitch) used by firmware step entry and step lights so grid edits are root-relative too (plan only covered recording) — found by test_step_entry_while_transposed_places_the_note_heard (mutation-checked RED) — cost: none.
Task 4: complete (snapshot /tmp/r2_snap/task4, tests: t_seq_engine 70/70, t_seq_fw 59/59, run.py only known-bad, t3/t_sched/t_midi/t_launch 0 FAIL)
Task 5: Ruling: first note into an armed pad while stopped goes through seq_begin (joins Logic if it's playing, else internal clock) rather than always the internal clock — matches how ▶/■ engages — cost: none.
Task 5: Ruling: tapping an armed pad with nothing played un-arms it (back to empty) — the plan's "down on ARMED → pad_close" applied to a pad with no notes — cost: none.
Task 5: Ruling: key shown on the bottom line ("v100 … D Dor"), velocity shortened to "v100" — 64 px fits ~10 characters, the plan's header slot was full — cost: cosmetic.
Task 5: Ruling: left click undoes per selected track (pad on Synth, pass on Drums/Bass); old undo test now selects Drums first.
Task 5: complete (snapshot /tmp/r2_snap/task5, tests: t_seq_fw 75/75, t_seq_engine 70/70, run.py only known-bad, t3/t_sched/t_midi/t_launch 0 FAIL, t_gfx 0 mismatches)
Task 6: Ruling: dropped the plan's test_downbeat_notes_sent_before_any_render_step — the harness can't run the main loop, and within a pass notes already go out before the screen; test_no_redraw_starts_on_the_downbeat_tick covers the fix. Added test_seq_screen_still_draws_in_small_steps as a regression guard (10 steps today; worst host step 0.29 ms) — it passes from the start, by design. Device timing of render steps still to be checked on the board (Task 8).
Task 6: Ruling: old test_redraw_only_on_bar_change_while_playing now expects the redraw one tick after the bar line (the behaviour this task changes).
Task 6: complete (snapshot /tmp/r2_snap/task6, tests: t_seq_fw 77/77)
Task 7: Ruling: webtest_seq now sends its two announced layers before state_done (the v2.5.4 sync self-check keeps retrying otherwise) — test-only.
Task 7: Ruling: sync log line shows "pads N/384 notes" (plan wording "pads: N/384 notes") and the panel's loop-length hint now reads Drums/Bass bars + Synth pad memory — cosmetic.
Task 7: complete (snapshot /tmp/r2_snap/task7, tests: t_seq_fw 78/78, webtest_seq/stream/push/lossy PASS, webtest2/3 no errors)
Final review: fresh reviewer (opus) — 1 Critical, 7 Important, 9 Minor.
Final: fixed C1 per-sub-step scan (event-to-event _fire_to, cached next grid entry with per-track edit counters, pad_next per pad, shared dirty flag, cheap idle poll) — test_playback_cpu_budget RED (0 pads 405,833 ops/s) → GREEN (27,879; 4 pads 39,931; 16 pads 72,892), suite 81/81 + 79/79.
Final: fixed I1 tuple per sub-step — removed with the C1 rewrite (no (BASS,) loop), covered by test_playback_cpu_budget.
Final: fixed I2 transport jump while a pad records — test_stop_while_pad_records_closes_it, test_logic_start_while_pad_records_closes_it RED→GREEN (+ test_armed_pad_stays_armed_through_stop).
Final: fixed I3 close on/after the bar line lost the first replay — test_close_on_or_after_bar_line_keeps_first_replay, test_auto_close_plays_downbeat_note_in_first_replay RED→GREEN; grace notes not doubled: test_note_played_in_close_grace_is_not_doubled.
Final: fixed I4 early downbeat hit silent after Start/Continue — test_early_downbeat_hit_plays_right_after_start, test_early_hit_plays_after_logic_continue RED→GREEN; test_negative_offset_on_step0… now requires the first downbeat too.
Final: fixed I5 recorded times one loop pass early — press() catches the clock up to its own ticks_ms; engine actions catch up to the last poll — test_press_catches_up_to_now RED (0) → GREEN.
Final: fixed I6 LED refresh every 80 ms on Synth — lights follow steps; only an armed pad blinks (0.125 s); recording pad is solid red — test_synth_pads_dont_refresh_lights_on_a_timer_while_playing RED (13) → GREEN.
Final: fixed (found during the fix pass) stale _tick_sub after restart and _fire_to re-entry from auto-close — caught by test_pad_never_leaves_notes_on and test_auto_close_inside_playback_doesnt_reenter (RED→GREEN).
Final: Ruling: I7 RAM — measure on the device after install; if free < 12 KB, PAD_POOL 384→256 (plan Task 8) — cost: ~1 KB per 128 pad notes.
Final: Ruling: Synth REC pad light is solid red instead of a fast blink — a fast blink needs the 80 ms refresh I6 removed — cost: cosmetic.
Final: Ruling: pad phase after Stop/Start stays locked to the absolute bar grid (reviewer declined) — keeps pads lined up with the Drums/Bass loops they were recorded against; a 2-bar pad recorded from an odd bar starts on its 2nd bar after Start — cost: a progression may restart mid-way after Stop/Start.
Final: Ruling: Logic guide path corrected to File › Project Settings › Recording (reviewer declined to judge; Apple forum + Logic manual list it as a project recording setting) — webtest_seq RED→GREEN.
Final: Ruling: other declined items (OLED step timing on device, monotonic precision for PAD_HOLD_S, pad recording during a track count-in, Bass/Synth on the same channel, 1 ms vs 1.3 ms resolution) stand as is — device-only, existing patterns, or the design's stated floor.
Final: minor (deferred): M1 pad_clear/undo of another pad while keys are held during recording shifts pool indexes held in _held (wrong slot gets the length).
Final: minor (deferred): M2 pool full on an armed pad's first note leaves an "on" pad with 0 notes.
Final: minor (deferred): M3 root change while a Bass key is held during recording leaves that note 1 step long.
Final: minor (deferred): M4 pad_close insertion sort / pad_clear compaction allocate and can stall tens of ms on big pads.
Final: minor (deferred): M5 small allocations outside the hot path (pad_set tuple test, _held entries, divmod in _advance).
Final: minor (deferred): M6 serial_send first stall sleeps up to 0.2 s without pause_playing.
Final: minor (deferred): M7 dead pad_arm now_ms parameter.
Final: minor (deferred): M8 v1 Synth steps beyond the old length get folded into pad 1 unsorted (silent, use pool space).
Final: minor (deferred): M9 holding a momentary pad + tapping Stop clears it (gesture collision; spec requires the gesture — Guy to decide).
Final: complete (snapshot /tmp/r2_snap/final; t_seq_engine 81/81, t_seq_fw 79/79, run.py only known-bad, t3/t_sched/t_midi/t_launch/t_gfx clean, all web tests PASS)
