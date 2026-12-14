# Arpeggiator + Note Repeat Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Clock-locked arpeggiator (with latch) and note repeat, toggled from the keyboard, set up in the app, and recordable.

**Architecture:**
- A new pure-logic module, `perform.py` (classes `Arp`, `Repeat`), works in sub-steps (96 per 16th) and emits note on/off through callbacks.
- `code.py` picks the clock source, feeds key presses in, and routes the emitted notes:
  - Smart/Manual/Drum: direct MIDI.
  - Sequencer: `seq.press` / `seq.release` on private key numbers, so recording works unchanged.
- The engine gains a `pitch=` override on `press`.

**Tech Stack:**
- CircuitPython 10.1.4, built to `.mpy` (`/tmp/mpy/build.sh` gains `perform.mpy`).
- Harness: a new `/tmp/harness/t_perform.py`, plus `t_seq_engine.py` and `t_seq_fw.py`.
- Playwright web test: `webtest_seq.py`.

**Spec:** `/mnt/user-data/outputs/2026-12-14-arp-repeat-design.md`

## Global Constraints

- **Rates in sub-steps:** `RATES = {"1/4":384,"1/8":192,"1/8T":128,"1/16":96,"1/16T":64,"1/32":48}`.
- **Patterns:** `PATTERNS = ("up","down","updown","random","played")`.
- **Octaves:** 1–3.
- **Note length:** half the rate.
- **Defaults:** up, 1/16, 1 octave, latch off, repeat 1/16.
- **Timing:** steps on multiples of the rate from sub-step 0. The first note sounds at once on a new set; later ones fall on the grid. Integer math only; nothing is allocated per poll except the event callback.
- **Arp pitches:** skip notes above 127 and below 0. Octave copies at +12 and +24.
- **Sequencer private keys:** arp notes use key numbers `100 + n`, repeat uses the real drum sound index.
- **Settings:** saved under `"perform"` in the pattern file, sent with `{"cmd":"set_perform", ...}`, and reported in `state.perform`.
- **Firmware version:** 2.8.0.
- **Install:** back up the device to `backup_v2.0.0/v2.7.1/` and verify md5s.

## Review Focus

1. **No stuck notes** from latch + mode switch, arp off mid-note, a settings change mid-note, Stop, or a clock-source switch. → `test_arp_never_leaves_notes_on` (T1) and `test_mode_change_stops_arp` (T3)
2. **A big jump in the clock** (source switch, or Logic relocating backwards) neither bursts many notes nor stalls the arp. → `test_arp_clock_jump_no_burst`
3. **Up-down with one note,** and **random with one note:** no crash or division by zero; the note just repeats. → `test_arp_single_note_patterns`
4. **Latch:** releasing every key, then pressing a new one, replaces the set and doesn't merge it. → `test_latch_new_press_replaces`
5. **A held drum pad whose repeat overlaps a sequencer record pass** records each repeat once. → `test_seq_drum_repeat_records_hits`

---

### Task 1: `perform.py` — Arp and Repeat logic

**Files:** Create `/mnt/user-data/outputs/perform.py`. Test: create `/tmp/harness/t_perform.py` (same runner style as `t_seq_engine.py`).

**Interfaces (produces):**
- `Arp(note_on, note_off)`
  - `note_on(pitch, vel)` / `note_off(pitch)` are callbacks.
  - Attributes: `pattern`, `rate`, `octaves`, `latch`, `on`.
  - Methods:
    - `key_down(kid, pitches, vel, now)`
    - `key_up(kid, now)`
    - `poll(now)` (sub-steps)
    - `stop()`: everything off, set cleared.
    - `set(pattern=None, rate=None, octaves=None, latch=None)`
- `Repeat(note_on, note_off)`
  - Attributes: `rate`, `on`.
  - Methods: `pad_down(pid, pitch, vel, now)`, `pad_up(pid)`, `poll(now)`, `stop()`.
- Constants: `RATES`, `PATTERNS`.

- [ ] **Step 1: Failing tests** in `t_perform.py`, using a recorder of `(now, "on"|"off", pitch)`:
  - `test_first_note_immediate_then_grid`: `key_down` at now=10 → on 60 at 10; next on at 96, then 192.
  - `test_up_down_updown_played_orders`: the set `[64, 60, 67]` pressed in that order gives:
    - up: 60, 64, 67, 60…
    - down: 67, 64, 60…
    - updown: 60, 64, 67, 64, 60, 64…
    - played: 64, 60, 67…
  - `test_octaves_add_copies`: up with octaves=2 on `[60, 64]` gives 60, 64, 72, 76.
  - `test_note_length_half_rate`: each off comes `rate // 2` after its on.
  - `test_release_stops_without_latch`: `key_up` of the last key → the current note off and no more ons.
  - `test_latch_keeps_cycling`: with latch, after every key is up the arp keeps playing the set.
  - `test_latch_new_press_replaces`: after all keys are up, `key_down` of a new chord → only its notes play.
  - `test_add_keys_while_held_extends_set`
  - `test_random_never_repeats_previous`: over 50 steps with 3 notes, no two consecutive notes are the same.
  - `test_arp_single_note_patterns`: one note under updown or random just repeats, with no error.
  - `test_skips_out_of_range`: 120 + 2 octaves → only ≤127 notes play.
  - `test_arp_clock_jump_no_burst`:
    - a jump from now=200 to now=20000 plays at most 1 note;
    - a backward jump to now=50 doesn't stall: a note follows within one rate.
  - `test_settings_change_next_step`: changing the rate mid-arp → the next on comes on the new grid.
  - `test_arp_never_leaves_notes_on`: a seeded random mix of key_down/up/set/stop/jumps → every on gets an off after `stop()`.
  - `test_repeat_first_hit_then_grid` / `test_repeat_two_pads` / `test_repeat_stop_offs`.
- [ ] **Step 2:** Run `python3 /tmp/harness/t_perform.py`. Expected: FAIL (no module).
- [ ] **Step 3:** Implement `perform.py`. Keep a fixed-size note list (max 24 pitches) and the step index. Next step time = `(now // rate + 1) * rate`. A clock jump of more than one rate re-grids from now without catching up.
- [ ] **Step 4:** Run. Expected: PASS.

### Task 2: Engine `press` pitch override

**Files:** Modify `seq_engine.py` (`press`). Test: `t_seq_engine.py`.

- **Produces:** `press(t, key, now_ms=None, pitch=None)`. When `pitch` is given it replaces `_pitch_fn(t, key)` (or `drum_notes[key]` for drums). `_held` still keys on `(t, key)`.
- [ ] **Step 1:** Failing tests:
  - `test_press_pitch_override_records_that_pitch`: Bass, key 105, pitch 47, while recording → the stored note is `stored(47)` on the nearest step.
  - `test_press_pitch_override_fills_pad`: pitch 70 into an armed pad.
- [ ] **Step 2:** Run. Expected: FAIL. **Steps 3–4:** implement, then run all engine tests. Expected: PASS.

### Task 3: Firmware integration

**Files:** Modify `code.py`. Test: `t_seq_fw.py`.

**Interfaces:**
- **Consumes:** T1 and T2.
- **Produces:**
  - `perf_now() -> int` (sub-steps), choosing in priority order:
    1. `seq.playing` → `seq._now_sub(ticks_ms())`;
    2. Logic running → `clock_ticks*16 +` interpolation;
    3. otherwise the free timer at `seq.bpm`.
  - `arp_main` (Smart/Manual), `arp_seq[1]`, `arp_seq[2]` (Bass/Synth), `rpt_main` (Drum mode), `rpt_seq` (Drums track).
  - `perf_poll()`, called every main-loop pass.
- **Hooks:**
  - **Smart/Manual press,** when `arp_main.on`: the computed notes go to `arp_main.key_down(key_number, notes, velocity, perf_now())` instead of `notes_on` (the teaching overlay still updates). On release → `key_up`.
  - **Drum press,** when `rpt_main.on`: `pad_down(key_number, note, velocity, perf_now())` replaces the direct note; release → `pad_up`.
  - **Sequencer note keys,** when that track's arp is on:
    - `key_down(kn, [seq_pitch(t, k)], seq.rec_vel, perf_now())`;
    - the arp callbacks call `seq.press(t, 100 + i, ticks_ms(), pitch=p)` / `seq.release(t, 100 + i)`, with slot `i` reused per pitch.
  - **Sequencer Drums sound keys,** when `rpt_seq.on`: the repeat callbacks call `seq.press(0, sound, ticks_ms())` / `seq.release(0, sound)`.
  - **Left click:**
    - Smart/Manual → toggle `arp_main.on`;
    - Drum → toggle `rpt_main.on`;
    - Sequencer with a track key held → toggle that track's helper (mark the track key used, so no paging/clear);
    - a plain sequencer click → undo, as before.
    - Popups: `ARP ON/OFF` / `RPT ON/OFF`.
  - **Screen:** the header tag shows `ARP` / `RPT` when the active helper is on.
  - **Stopping:** a mode change or `seq.stop` → every helper's `stop()`.
  - **Settings:**
    - `set_perform {pattern, rate, octaves, latch, repeat}` applies to all arps and repeats;
    - saved in `seq_save` under `"perform"` and loaded at boot;
    - `state.perform` returns them.
- [ ] **Step 1: Failing tests:**
  - `test_smart_arp_toggle_and_ripple`
  - `test_manual_arp_plays_held_note_on_grid`
  - `test_drum_repeat_retriggers`
  - `test_seq_track_key_click_toggles_arp_not_undo`
  - `test_seq_arp_fills_pad`
  - `test_seq_drum_repeat_records_hits`
  - `test_mode_change_stops_arp`
  - `test_set_perform_roundtrip_and_saved`
  - `test_header_shows_arp`
  - `test_version_2_8_0`
- [ ] **Step 2:** Run. Expected: FAIL. **Steps 3–4:** implement, then run all suites. Expected: PASS.

### Task 4: App settings

**Files:** Modify `index.html` (Settings → "Arp & Repeat"). Test: `/tmp/webtest_seq.py`.

- **Produces:**
  - Controls: `#perfPattern`, `#perfRate`, `#perfOct`, `#perfLatch`, `#perfRepeat`, `#perfApply`.
  - Apply sends `{cmd:'set_perform', pattern, rate, octaves, latch, repeat}`.
  - The controls are filled from `state.perform`.
- [ ] **Step 1: Failing web test:** the controls exist with the defaults; Apply sends the payload; a state with `perform` fills them.
- [ ] **Step 2:** FAIL. **Steps 3–4:** implement, then run all web tests. Expected: PASS.

### Task 5: Build, review, install

- [ ] Add `perform.mpy` to `build.sh` and `perform.py` to `t_launch.py`'s copied files, then build. Expected: header `43 06 00 1f` and 2.8.0.
- [ ] Run every suite.
- [ ] Final review by a fresh reviewer, then one fix pass (each fix RED→GREEN).
- [ ] Back up the device to `backup_v2.0.0/v2.7.1/`. Commit `perform.mpy`, `seq_engine.mpy`, the sources, `voyager_fw.mpy` and `index.html`, plus the docs. Verify md5s.
