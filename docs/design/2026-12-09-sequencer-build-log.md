# SDD ledger — plan: /mnt/user-data/outputs/2026-12-09-sequencer-plan.md
Spec: /mnt/user-data/outputs/2026-12-09-sequencer-design.md (approved)
Setup: Ruling: no git repo (CircuitPython drive + iCloud folder) — progress tracked in this ledger, checkpoints copied to /tmp/checkpoints/<task>/ instead of commits; task-start/task-done scripts not usable — cost if wrong: no per-commit diff history (mitigated by checkpoints).
Pre-flight: T2 consumes T1 Track/SeqEngine; T3 consumes T1-2 (pos/tick); T4 consumes engine start/stop/continue_at/clock_tick/run_internal; T5 consumes T4 globals + engine press/release/arm/disarm/toggle/delete/set_length/clear/undo; T6 consumes firmware protocol. No conflicts found.
Task 1: complete (checkpoint /tmp/checkpoints/t1, tests: python3 t_seq_engine.py → 8 passed, mpy-cross OK)
Task 2: Ruling: plan's tests assumed step 0 plays at Start; MIDI spec says playback begins on the first clock tick after Start/Continue — engine follows the spec (else Voyager drums sound ~1 tick/20 ms ahead of Logic), tests adjusted — cost if wrong: none audible. Ruling: added start_internal(now) (plan named only run_internal) so the internal clock has a time origin — cost: none.
Task 2: complete (checkpoint t2, tests: python3 t_seq_engine.py → 16 passed, mpy-cross OK)
Task 3: Ruling: undo keeps one pass (spec: 'Undo depth: one pass'); a 'pass' = one loop of the track being recorded (arm(track=...)), else 16 steps — cost: undo granularity on mixed-length tracks.
Task 3: complete (checkpoint t3, tests: python3 t_seq_engine.py → 25 passed, mpy-cross OK)
Task 4: complete (checkpoint t4, tests: t_seq_fw.py → 8 passed; all prior suites green except known-bad run.py 'smart B chord label'; mpy OK)
Task 5: Ruling: arming while Logic is stopped — Logic sends no clock while stopped, so 'Logic stopped' can't be told apart from 'no Logic'; arming then starts the internal count-in, and if Logic later presses play, Logic takes over (Start resets to step 1) — cost: someone expecting arm-then-wait-for-Logic gets an internal count-in; with Logic playing, arming waits for the next bar exactly as specced.
Task 5: Ruling: added test + fix so background playback doesn't request a screen redraw every bar in other modes (spec: other modes only show a play marker) — cost: none.
Task 5: Ruling: SEQ status line reads 'bar1/4' (no space) so it fits beside the tempo in 64 px — cost: cosmetic.
Task 5: complete (checkpoint t5, tests: t_seq_fw.py → 23 passed; all suites green except known-bad run.py assertion; mpy: voyager_fw 42 KB, seq_engine 5 KB)
Task 6: Ruling: fixed pre-existing app crash found by the new test — a lost 'layer' message left gaps that Array.map skips, so selecting the layer crashed; now Array.from fills gaps with default layers — cost: none.
Task 6: complete (checkpoint t6, tests: webtest_seq.py → PASS (4 checks), t_seq_fw.py → 25 passed, earlier web tests no page errors)
Final review: fresh reviewer (general-purpose, opus) — With fixes. Focus items 1-5 confirmed correct. Fix pass: C1, I1-I7. Minors M1-M10 deferred.
Final: Ruling: I3 (Logic Start always starts the sequencer) — sequencer now follows Logic's transport only once 'engaged' (▶/■ or arm pressed in SEQ, joining Logic if it's playing); ▶/■ stop disengages; boot = not engaged — reasonable person doesn't expect last session's groove to play into whatever Logic track is selected — cost if wrong: Guy has to press ▶/■ once per session to make the loop follow Logic.
Final: Ruling: 6 pre-fix firmware tests encoded the old behaviour (Logic Start always drives the sequencer; synchronous redraw while playing) — updated to engage first / drain the stepped redraw, per the I3 ruling and I5 fix — cost: none.
Final: fixed C1 internal clock float drift — integer ticks_ms + exact remainder; test_internal_clock_accurate_after_long_uptime_and_wrap RED→GREEN (+ 120/174 bpm test now on int ms), suite 29/29 engine
Final: fixed I1 overdub clobbers/undo deletes existing note — test_overdub_existing_note_survives_undo RED→GREEN
Final: fixed I2 ▶/■ / arm while Logic playing — joins Logic's song position (engine.join); test_tap_play_joins_logic_when_logic_playing, test_hold_play_arms_into_logic, test_join_logic_mid_bar RED→GREEN
Final: fixed I3 per ruling (engagement) — test_logic_start_ignored_until_engaged RED→GREEN
Final: fixed I4 mid-bar redraws on note/step keys; gc skipped while playing — test_note_key_mid_bar_does_not_redraw RED→GREEN
Final: fixed I5 blocking redraw on mode change / serial state pauses; catch-up = 1 step — test_mode_change_while_playing_renders_in_chunks, test_serial_state_keeps_sequencer_running, test_short_stall_is_caught_up RED→GREEN
Final: fixed I6 idle animation during playback — test_idle_not_entered_while_seq_playing RED→GREEN
Final: fixed I7 SPP while running ignored — test_spp_while_following_relocates RED→GREEN
Final: Ruling: t_launch.py hung because the scratch copy lacked seq_engine (launcher correctly showed its error and idled) — test now copies seq_engine; on device seq_engine.mpy is installed alongside — cost: none.
Final suites: engine 29/29, firmware 33/33, launcher 3/3, run/t3/t_sched/t_midi green (known-bad run.py assertion only), gfx 0 mismatches, web PASS.
Final: minor (deferred): M1 count-in screen shows COUNT 4 for the whole bar (no 4-3-2-1 countdown)
Final: minor (deferred): M2 stale _skip can survive Stop->Start in one edge case (first-pass hit missing) — partly addressed: start_internal/join now clear it
Final: minor (deferred): M3 changing a channel in the app while holding a note key can leave that note hanging
Final: minor (deferred): M4 a held live note and the same pattern note cut each other short (no stuck notes)
Final: minor (deferred): M5 pattern written to flash on every stop even when unchanged; not saved on clock timeout
Final: minor (deferred): M6 save not fully atomic (power loss between remove and rename leaves only pattern.json.tmp)
Final: minor (deferred): M7 re-arming while recording / switching tracks mid-recording changes undo pass size
Final: minor (deferred): M8 per-step allocation (MIDI message objects, LED colour tuples, _skip rebuild)
Final: minor (deferred): M9 app settings panel doesn't refresh loop lengths/Apply state live; no warning that settings need save mode
Final: minor (deferred): M10 MIDI parser keeps SPP as running status; Continue without fresh SPP reuses old position
