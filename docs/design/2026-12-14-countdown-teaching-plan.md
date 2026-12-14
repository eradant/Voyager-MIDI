# Count-in Countdown + Teaching Overlay Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** The count-in bar shows a 4-3-2-1 countdown, and holding a Smart-mode chord lights the single-note keys that make it up.

**Architecture:**
- **Countdown:** `seq_on_step` allows a redraw on each count-in beat, and `draw_seq` shows the beats left large.
- **Overlay:** a `teach_map` (chord key number → grid indices) feeds `get_idle_color`, so every existing refresh path shows the overlay.

**Tech Stack:** CircuitPython 10.1.4 firmware (`/mnt/user-data/outputs/code.py`), built to `.mpy` with `/tmp/mpy/build.sh`. Harness tests in `/tmp/harness/t_seq_fw.py`.

**Spec:** `/mnt/user-data/outputs/2026-12-14-countdown-teaching-design.md`

## Global Constraints
- **Firmware version** `2.7.1`.
- **Overlay colour** `TEACH_WHITE = (70, 70, 70)`.
- **No allocation in the main loop beyond what chord presses already do.** Overlay sets are built once per chord press and release.
- **Install:** back up to `backup_v2.0.0/v2.7.0/` and verify every write by md5.

## Review Focus
1. **Two overlapping chords:** releasing one leaves the shared keys white. → `test_teach_two_chords_union`
2. **Mode switch while holding a chord** leaves no white keys behind. → `test_teach_cleared_on_mode_change`
3. **A Sub-modifier note below row 2** lights the same note name on row 2. → `test_teach_sub_note_falls_back_to_pitch_class`

---

### Task 1: Count-in countdown

**Files:** Modify `code.py` (`seq_on_step`, `draw_seq`). Test `t_seq_fw.py`.

- [ ] **Step 1: Failing tests.**
  - `test_count_in_redraws_each_beat`: `seq.start_internal(t, count_in=True)`, clear `seq_redraw_ok`, run the clock to the 2nd beat, then `screen_may_update` is True.
  - `test_count_in_shows_beats_left`: with `count_in` at 4/3/2/1, the screen text contains that number on its own.
- [ ] **Step 2:** Run `python3 t_seq_fw.py`. Expected: the 2 new tests FAIL.
- [ ] **Step 3: Implement.**
  - In `seq_on_step`, set `seq_redraw_ok = True` and `ui_dirty = True` while `seq.count_in` at `pos % 4 == 0`.
  - In `draw_seq`, during the count-in, `txt_c(str(seq.count_in), 41, size=2)` replaces the middle area, and the state line reads "COUNT IN".
- [ ] **Step 4:** Run. Expected: all PASS.

### Task 2: Teaching overlay

**Files:** Modify `code.py` (Smart branch of key press and release, `get_idle_color`, mode change). Test `t_seq_fw.py`.

**Interfaces:**
- **Produces:** `teach_map: dict` (key_number → set of grid indices), `teach_keys() -> set`, `teach_update()` (repaints the affected keys), `TEACH_WHITE`.

- [ ] **Step 1: Failing tests** (Smart mode, C Ionian, octave default):
  - `test_teach_chord_lights_its_notes`: hold the row-3 col-0 chord → keys (1,0), (1,2), (1,4) are `TEACH_WHITE`; release → back to idle colours.
  - `test_teach_upper_notes_on_octave_row`: the col-5 chord (A C E) → (1,5), (0,0), (0,2).
  - `test_teach_includes_modifier_notes`: hold the +7th modifier (3,0), then the col-0 chord → (1,6) lit as well.
  - `test_teach_two_chords_union`: hold the col-0 and col-2 chords, then release col 0 → (1,2) and (1,4) are still white and (1,0) is not.
  - `test_teach_cleared_on_mode_change`: hold a chord, switch to Manual → no key is `TEACH_WHITE`.
  - `test_teach_sub_note_falls_back_to_pitch_class`: Sub modifier (3,6) + col-0 chord → (1,0) lit.
  - `test_teach_not_in_manual_mode`: a Manual-mode chord lights nothing white.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3: Implement.**
  - On a Smart row-3 press, map each sounding note:
    - exact match on rows 2/1: `get_diatonic_note(col, 0)` and `get_diatonic_note(col, 1)`;
    - otherwise the row-2 key with the same note name (pitch class).
  - Store the result under the key number, then repaint.
  - On release, pop the entry and repaint.
  - Clear the map on a mode change.
  - `get_idle_color` in Smart mode returns `TEACH_WHITE` for indices in `teach_keys()`.
- [ ] **Step 4:** Run all harness suites. Expected: all PASS, apart from the known-bad `run.py` chord-label check.

### Task 3: Build and install
- [ ] Bump the version to 2.7.1, run `bash /tmp/mpy/build.sh`, and run every suite.
- [ ] Back up the device to `backup_v2.0.0/v2.7.0/`, commit the `.mpy` files and sources, and verify md5s.
