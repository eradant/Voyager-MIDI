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
Install 1 failed on device: "memory allocation failed, allocating 4168 bytes" at boot.
Mem: fixed main loop now a function (launcher: import, gc.collect, voyager_fw.main()) so the module's start-up bytecode is freed — test_main_loop_is_a_function_not_module_code RED→GREEN
Mem: fixed layer strings shared + tuples — test_layer_strings_shared_and_lists_compact RED→GREEN (caught: re-sanitizing tuples emptied chords; fixed)
Mem: Ruling: t_sched "shortcut layer refreshes after 0.05 s" fails on v2.7.1 too — pre-existing test-data issue, not a regression
Install 2 failed: same 4168-byte MemoryError at voyager_fw.py:2840 (def g_pixel) — the module name table rehashing 389→521 slots (521*8 = 4168) when the 390th global is defined; v2.8.0 added ~30 globals, moving that point late into boot.
Mem: fixed name table grown first thing (fill+delete 400 names) — test_name_table_grown_before_anything_else RED→GREEN
Mem: fixed layers/pattern load moved into start(), called from main() after the launcher frees the start-up code — test_layers_load_after_startup_code_is_freed RED→GREEN; suites t_seq_fw 121/121, t_perform 21/21, t_seq_engine 105/105
Install 3 booted: free RAM after load 14096; user reports sluggish mode changes + sequencer stutter (GC pressure).
Mem: fixed only the active layer in RAM (others are {name,file}, read on demand; one cached; unsaved pushes stay whole) — test_saved_layers_are_stubs_and_one_is_cached, test_switching_layer_loads_it_and_drops_the_old_one, test_state_stream_sends_every_layer_keeps_one_cached, test_saved_push_becomes_stub_and_reads_back RED→GREEN; test_unsaved_push_stays_in_ram_across_switches pins existing behaviour. Harness tests that mutated layers in place now go through layer_data().
Mem: Ruling: switching to a custom layer now reads its file (est. 30-80 ms) — trade for ~15 KB RAM and far fewer GC pauses — cost if wrong: a noticeable pause when turning through layers
Install 4 (lazy layers) failed: could not read layers at 17.6 KB free. Rolled back to v2.7.1 -> also MemoryError in load_custom_layers; v2.7.0 boots but skips custom_02/03 (7.4 KB free). Root cause predates arp.
Measured on device (memcheck.py): heap 163.5 KB; adafruit_midi 10 KB, adafruit_hid 8 KB, ssd1306+framebuf 10.5 KB, seq_engine code 23.4 KB + buffers 10.4 KB, perform 3.2 KB, raw layer JSON 7-12 KB each while loading.
Mem: Ruling: lazy layers reverted (parsed layers are only ~3.5 KB; loading on switch needed a 7-12 KB transient and added pauses) — cost if wrong: ~3.5 KB
Mem: fixed vio.py replaces adafruit_midi/hid/ssd1306 (4 KB) — t_vio.py byte-for-byte differential tests vs the real Adafruit libraries (MIDI 3000 msgs, keyboard 4000 ops, consumer 500 ops, display start-up + show + error-screen drawing); caught missing poweron 0xAF; test_firmware_uses_vio_not_the_big_adafruit_libraries RED→GREEN; all suites green (t_seq_fw 123/123)
Install 5 (vio + all layers in RAM): free RAM after load 30064 (was 7420 on v2.7.0 with 2 layers skipped).
```
