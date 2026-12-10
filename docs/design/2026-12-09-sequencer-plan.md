# Voyager Sequencer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a 3-track live-recording loop sequencer (Drums / Bass / Synth, 1–4 bars, Logic-synced) to the Voyager keyboard firmware and configurator.

**Architecture:** A pure, hardware-free engine module (`seq_engine.py`) owns the pattern data, timing, recording and editing. It emits MIDI through a callback and is unit-tested on the desktop. The firmware (`voyager_fw.py`) adds a SEQ mode that maps keys, knobs, LEDs and the OLED onto the engine, and routes MIDI clock/SPP into it. Both are precompiled to `.mpy` with mpy-cross 10.1.4.

**Tech Stack:** CircuitPython 10.1.4 (RP2040), mpy-cross 10.1.4 (`/tmp/mpy/mpy-cross`), desktop harness with stubs (`/tmp/harness`, CPython + adafruit_framebuf), web app (vanilla JS, WebSerial), Playwright for app tests.

**Spec:** `docs/design/2026-12-09-sequencer-design.md` (approved 2026-12-09)

## Global Constraints

- Steps: 16 per bar, **6 MIDI-clock ticks per step** (24 ppqn).
- Track lengths: **1, 2 or 4 bars** (16 / 32 / 64 steps). Max 64 steps per track.
- Channels (defaults): **Drums ch 10, Bass ch 2, Synth ch 3**. Internal tempo default **120 BPM**.
- Default drum notes: **36, 38, 42, 46, 39, 45, 37, 49** (Kick, Snare, CH, OH, Clap, Low tom, Rim, Crash).
- Bass base octave **2**, Synth base octave **4**; notes from the current root + scale (`current_root_index`, `MODES[MODE_NAMES[current_mode_index]]`), 8 keys = degrees 1–7 + octave.
- Up to **4 notes starting per step** per melodic track. Notes outside 0–127 are skipped.
- No allocation in the per-tick playback path (fixed bytearrays). Pattern RAM < 4 KB.
- While SEQ is playing, the OLED redraws only on bar changes / state changes.
- Playback continues when leaving SEQ mode; other screens show a play marker.
- Patterns auto-save to `/seq/pattern.json` on stop, only if `fs_writable()`; loaded at boot.
- Firmware files: master source `/mnt/user-data/outputs/code.py` → `voyager_fw.py` → `voyager_fw.mpy`; new `seq_engine.py` → `seq_engine.mpy` (both at CIRCUITPY root; sources also in `/source/`).
- Not a git repo: each task's "commit" step is "run the full harness and keep a copy of the file(s) in `/tmp/checkpoints/<task>/`".

## Review Focus

1. **Logic's Stop arrives while bass notes are held** — every sounding note must get a NoteOff (no hanging notes). Test in Task 2.
2. **Track length changed while playing** (4 → 1 bar mid-loop) — playback wraps to the new length on the next step without skipping or a burst of notes. Test in Task 2.
3. **Key pressed exactly at the loop's end, recorded into step 0 of the next pass** — heard once now, not again on that pass's step 0. Test in Task 3.
4. **Logic starts mid-song (Continue after SPP at bar 7)** — all three tracks resume at the right step for their own lengths. Test in Task 2.
5. **Clock stops arriving without a Stop (Logic quit, cable pulled)** — after 1 s with no ticks, the engine stops and releases notes. Test in Task 4.

---

### Task 1: Engine pattern data and editing

**Files:**
- Create: `/mnt/user-data/outputs/seq_engine.py`
- Test: `/tmp/harness/t_seq_engine.py`

**Interfaces:**
- Produces:
  - `DRUMS, BASS, SYNTH = 0, 1, 2`; `STEPS_MAX = 64`; `NOTES_PER_STEP = 4`; `DRUM_SOUNDS = 8`
  - `class Track(kind: str, ch: int)`, where `kind` is `"drum"` or `"melodic"`:
    - Attributes `kind`, `ch` (0–15), `bars` (1/2/4) and `steps` (property, `bars*16`).
    - Drum hits in `hits: bytearray(64*8)`, velocity with 0 = off, index `step*8+sound`.
    - Melodic notes in `notes: bytearray(64*4*3)`, slot `(step*4+i)*3` = pitch, vel, len; pitch 255 = empty.
  - `Track.set_hit(step:int, sound:int, vel:int)`, `Track.toggle_hit(step, sound, vel) -> bool` (new state), `Track.add_note(step, pitch, vel, length) -> bool` (False if 4 slots full), `Track.delete_step(step)`, `Track.clear()`, `Track.has_any(step:int, sound:int|None=None) -> bool`
  - `class SeqEngine(send)`: `send(status:int, ch:int, d1:int, d2:int)` is called for each MIDI message (status 0x90/0x80).
    - `tracks: list[Track]`
    - `set_length(t:int, bars:int)`: only 1/2/4 are accepted; shortening keeps the data beyond the end.
    - `clear(t)`
    - `undo() -> bool`: removes every event added in the last recording pass, recorded as a list of `(t, step, kind, a, b)`.
    - `to_dict() -> dict`, `from_dict(d: dict)`: lengths, channels and data as lists of ints; must round-trip.

- [ ] **Step 1: Write failing tests** `test_toggle_hit`, `test_add_note_four_slots_max` (5th returns False), `test_delete_step_removes_all_notes_starting_there`, `test_shorten_keeps_hidden_data` (set_length 4→1→4 restores a bar-3 note), `test_set_length_rejects_3`, `test_roundtrip_dict`, `test_pattern_ram_under_4k` (sum of bytearray sizes < 4096).
- [ ] **Step 2:** Run `python3 /tmp/harness/t_seq_engine.py`. Expected: FAIL (`No module named seq_engine`).
- [ ] **Step 3:** Implement `Track` and the editing half of `SeqEngine` in `seq_engine.py`. CircuitPython-compatible only: no dataclasses, no typing imports, no f-string `=` specifiers.
- [ ] **Step 4:** Run the tests. Expected: all PASS. Also run `/tmp/mpy/mpy-cross -O1 seq_engine.py`, which must compile without errors.
- [ ] **Step 5:** Checkpoint: copy to `/tmp/checkpoints/t1/`.

### Task 2: Engine playback timing

**Files:**
- Modify: `/mnt/user-data/outputs/seq_engine.py`
- Test: `/tmp/harness/t_seq_engine.py`

**Interfaces:**
- Consumes: Task 1 `Track`, `SeqEngine`.
- Produces:
  - `SeqEngine.playing: bool`, `pos: int` (absolute step since start), `tick: int` (0–5 within the step), `bpm: int`
  - `start()`: pos=0, tick=0, plays step 0 immediately.
  - `stop()`: NoteOff for every sounding note; playing=False.
  - `continue_at(step:int)` (from SPP: SPP 16th count = step).
  - `clock_tick() -> bool`: True when a new step starts.
  - `run_internal(now: float) -> None`: generates ticks at `bpm` from `time.monotonic()`-style `now`, catching up at most 2 ticks per call.
  - `track_step(t:int) -> int` = `pos % tracks[t].steps`
  - `on_step(cb)`: an optional callback `cb(pos)` for the UI.
- Playing a step:
  - First, NoteOffs for notes whose remaining length hits 0. A fixed table `sounding: bytearray(3*16*2)`, with up to 16 sounding notes per track as pitch and steps-left, and pitch 255 = free.
  - Then NoteOns for each track at `track_step(t)`.
  - Drum hits get an immediate NoteOff on the next step.

- [ ] **Step 1: Write failing tests:**
  - `test_six_ticks_per_step`
  - `test_drum_hit_plays_on_its_step_each_loop` (1 bar, hit on step 4, 3 loops → 3 NoteOns at pos 4, 20, 36)
  - `test_bass_note_length_3_off_after_3_steps`
  - `test_tracks_different_lengths_align` (drum 1 bar, bass 4 bars; at pos 64 both at step 0)
  - `test_stop_releases_held_notes` (Review Focus 1)
  - `test_length_change_while_playing` (Review Focus 2: bass 4→1 at pos 40, next step plays `41 % 16`, at most the notes of one step sent)
  - `test_continue_at_spp` (Review Focus 4: continue_at(16*7) → drum step 0, bass(2 bars) step 16)
  - `test_internal_clock_120_and_174_bpm` (simulated `now`; step interval 0.125 s at 120 and 0.0862 s at 174, ±1 ms)
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement the playback methods listed in Interfaces, with no allocation in `clock_tick`/`_play_step`.
- [ ] **Step 4:** Run. Expected: all PASS; mpy-cross compiles.
- [ ] **Step 5:** Checkpoint `/tmp/checkpoints/t2/`.

### Task 3: Engine live recording

**Files:**
- Modify: `/mnt/user-data/outputs/seq_engine.py`
- Test: `/tmp/harness/t_seq_engine.py`

**Interfaces:**
- Consumes: Tasks 1–2.
- Produces:
  - `armed: bool`, `recording: bool`, `count_in: int` (beats left, 0 = none), `rec_vel: int` (default 100)
  - `arm(internal: bool)`:
    - When playing, recording starts at the next bar line (`pos % 16 == 0`).
    - When stopped and `internal`, it starts playback with a 1-bar count-in (`count_in` 4→1; no recording, no pattern playback during it).
    - When stopped and not `internal`, it waits for `start()`.
  - `disarm()`: ends the pass and keeps the data.
  - `press(t:int, key:int)` and `release(t:int, key:int)`, where `key` 0–7 is the drum sound or scale degree. Timing comes from the engine's own `pos`/`tick`. The melodic pitch comes from `pitch_fn(t, key) -> int`, set via `set_pitch_fn`. Either way the note is always monitored live (NoteOn now / NoteOff on release); while recording it's written in quantised.
- Quantise rules:
  - If `tick < 3`, the note goes in the current step; otherwise in the next step, and it's added to `skip_once` so that step's playback this pass doesn't retrigger it.
  - Length = steps between the press step and the release step, minimum 1, maximum = track steps.
- Every added event is appended to the current pass list; `undo()` uses the last finished or ongoing pass.

- [ ] **Step 1: Write failing tests:**
  - `test_record_quantise_early_and_late` (tick 2 → same step; tick 4 → next step)
  - `test_record_length_from_hold`
  - `test_monitoring_without_recording_writes_nothing`
  - `test_recording_starts_at_next_bar`
  - `test_count_in_then_record` (internal)
  - `test_no_double_trigger_at_loop_wrap` (Review Focus 3: press at pos 15 tick 5 on a 1-bar loop → one NoteOn total at that moment, none at pos 16)
  - `test_overdub_and_undo_last_pass_only`
  - `test_chord_recorded_in_one_step`
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement the recording methods.
- [ ] **Step 4:** Run. Expected: all PASS; mpy-cross compiles.
- [ ] **Step 5:** Checkpoint `/tmp/checkpoints/t3/`.

### Task 4: Firmware wiring — clock, SPP, background play, persistence

**Files:**
- Modify: `/mnt/user-data/outputs/code.py` (v2.4.0 → v2.5.0): `handle_midi_in`, `clock_tick`, main loop, state section, boot load.
- Test: `/tmp/harness/t_seq_fw.py` (stubs as in `t_midi.py`)

**Interfaces:**
- Consumes: `SeqEngine` (Tasks 1–3).
- Produces:
  - Module globals `seq` (the `SeqEngine`, created with `send=lambda st,ch,a,b: midi.send(NoteOn(a,b) if st==0x90 else NoteOff(a,b), channel=ch)`) and `PLAY_MODE_SEQ` (= `n + 3`; `total_modes()` becomes `+4`).
  - `seq_save()` (to `/seq/pattern.json` if `fs_writable()`) and `seq_load()`.
- MIDI parser changes:
  - System common 0xF2 is parsed as SPP (2 data bytes, LSB first) and passed to `seq.continue_at(spp)`.
  - 0xFA → `seq.start()`. 0xFB → resume at the last SPP. 0xFC → `seq.stop()` then `seq_save()`.
  - 0xF8 → `seq.clock_tick()`.
- Main loop:
  - If no clock has arrived for 1 s and the sequencer is being clocked by Logic, call `seq.stop()` (Review Focus 5).
  - Otherwise, if it's running on the internal clock, call `seq.run_internal(now)` every pass.
- Playback is independent of `current_play_mode`. `on_mode_change()` must NOT stop the sequencer; `all_notes_off()` must not touch the engine's notes.

- [ ] **Step 1: Write failing tests:**
  - `test_spp_then_continue_positions_engine`
  - `test_logic_start_stop_drive_engine`
  - `test_clock_timeout_stops_and_releases` (Review Focus 5)
  - `test_playback_continues_after_mode_change`
  - `test_pattern_saved_on_stop_when_writable_only`
  - `test_pattern_loaded_at_boot`
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement the changes listed in Interfaces.
- [ ] **Step 4:** Run `t_seq_fw.py` plus all existing suites (`run.py t3.py t_sched.py t_gfx.py t_midi.py t_launch.py`). Expected: all PASS (except the known-bad `smart B chord label` assertion in `run.py`).
- [ ] **Step 5:** Checkpoint `/tmp/checkpoints/t4/`.

### Task 5: Firmware SEQ mode — keys, knobs, LEDs, screen

**Files:**
- Modify: `/mnt/user-data/outputs/code.py`: `handle_key_event`, `handle_encoders`, `get_idle_color`, the OLED section (new `draw_seq()`), `get_mode_label`, `is_music_mode`, `screen_may_update`.
- Test: `/tmp/harness/t_seq_fw.py`

**Interfaces:**
- Consumes: Task 4 globals; engine API.
- Produces:
  - `seq_track` (selected 0–2), `seq_sound` (selected drum sound 0–7), `seq_page` (None = follow playback, else bar 0–3), `seq_oct` (per-track octave offset)
  - `seq_led_refresh()`: recomputes all 28 key colours from engine state, called on step change and edits.
- Key map (row, col):
  - Steps: rows 0–3 × cols 0–3, step index `bar*16 + row*4 + col`.
  - (0,4) Drums, (1,4) Bass, (2,4) Synth, (3,4) ▶/■.
  - Right block: (r,5) = key `r*2`, (r,6) = key `r*2+1`.
- Gestures, exactly as in the spec's "Knobs in sequencer mode" table and "Recording" / "Editing" / "Loop length" sections:
  - Hold ▶/■ ≥ 0.5 s = arm; tap ▶/■ = play/stop, or end recording while recording.
  - Hold a track key + tap ▶/■ = clear that track.
  - Hold a track key + right turn = length.
  - Tap the selected track key = page to the next bar / back to follow.
- LED colours: drums `#FF8C00`, bass `#2288FF`, synth `#9B5CF0`; playhead white; empty steps dark with a glow on `col == 0`; ▶/■ green when playing and red when recording (flashing while armed). Drawn through the existing `pixels`.
- Screen `draw_seq()`:
  - Header "SEQ" with the track name.
  - Lines: `bar x/len`, tempo with `>`/`|`, `REC` (or the count-in number).
  - Selected sound name (Drums) or `oct N vel V` (Bass/Synth).
- Redraw rule: while `seq.playing`, `screen_may_update` allows a redraw only on bar change or state change (set a flag in the `on_step` callback when `pos % 16 == 0`). Other modes show `>` next to the header while `seq.playing`.

- [ ] **Step 1: Write failing tests:**
  - `test_step_key_toggles_selected_drum_sound`
  - `test_melodic_step_tap_deletes`
  - `test_track_hold_plus_right_turn_sets_length`
  - `test_hold_play_arms_tap_stops`
  - `test_hold_track_tap_play_clears_only_that_track`
  - `test_page_follow_and_pin`
  - `test_note_keys_use_scale_and_octave` (C Ionian, bass oct 2: key0=36, key7=48)
  - `test_led_playhead_and_steps`
  - `test_seq_screen_renders_no_overflow` (render with the framebuf harness and save `OLED_seq.png`)
  - `test_redraw_only_on_bar_change_while_playing`
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement the SEQ mode as described in Interfaces.
- [ ] **Step 4:** Run all suites. Expected: PASS. Compile with mpy-cross. Look at `OLED_seq.png`.
- [ ] **Step 5:** Checkpoint `/tmp/checkpoints/t5/`.

### Task 6: Configurator — SEQ view and settings

**Files:**
- Modify: `/mnt/user-data/outputs/index.html`; firmware `handle_serial_command` and `serial_send_state` in `code.py`
- Test: `/tmp/webtest_seq.py` (Playwright)

**Interfaces:**
- Consumes: firmware protocol.
- Produces:
  - Firmware `state` gains `"seq": {"ch":[10,2,3], "drums":[36,38,42,46,39,45,37,49], "bpm":120, "bars":[1,1,1]}` (channels 1-based).
  - New command `{"cmd":"set_seq","ch":[…],"drums":[…],"bpm":int}`, acked with `{"type":"ack","cmd":"set_seq"}`. Values are validated: ch 1–16, notes 0–127, bpm 20–300.
  - The app adds "Sequencer" to the Built-in list.
    - Selecting it switches the keyboard to SEQ (`deviceModeIndex('seq')` = `deviceLayerCount + 3`).
    - It shows a read-only 4×4 / track / sounds diagram and a settings panel (3 channel inputs, 8 drum note inputs with GM names, tempo) with an Apply button.

- [ ] **Step 1: Write failing tests** `seq_in_builtin_list`, `selecting_seq_sends_set_mode_n_plus_3`, `apply_sends_set_seq_with_validated_values`, `state_seq_fields_populate_panel`, plus the firmware test `test_set_seq_validates_and_acks` in `t_seq_fw.py`.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement the view, panel and command. Also update `deviceModeIndex` and `markBuiltinOnDevice` so they handle the 4th built-in mode.
- [ ] **Step 4:** Run the web tests, `node --check`, and all firmware suites. Expected: PASS.
- [ ] **Step 5:** Checkpoint `/tmp/checkpoints/t6/`.

### Task 7: Build, install, verify

**Files:** `voyager_fw.py`/`.mpy`, `seq_engine.py`/`.mpy`, `index.html`; device `/Volumes/CIRCUITPY`, `docs/`.

- [ ] **Step 1:** Generate `voyager_fw.py` from `code.py`: apply the same header and `vshared` transform as v2.4. Then compile both modules with `/tmp/mpy/mpy-cross -O1` and check the headers are `43 06 00 1f`.
- [ ] **Step 2:** Run every harness suite and the Playwright tests. Expected: all PASS except the known-bad `smart B chord label` assertion in `run.py` (from earlier sessions).
- [ ] **Step 3:** Back up the device's current `code.py`, `voyager_fw.mpy` and `vshared.py` to `backup_v2.0.0/v2.4.0/`. Then install `seq_engine.mpy`, `voyager_fw.mpy` and the sources in `/source/`, with the launcher unchanged. Install the app to `docs/index.html`. Verify md5 sums match.
- [ ] **Step 4:** Ask Guy to read back the "free RAM after load" line (it must stay ≥ 40 KB), and to try a 1-bar drum groove plus a 4-bar bassline with Logic playing.
