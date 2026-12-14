# Voyager Sequencer Round 2 (Synth Pads, Exact Feel) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the Synth step grid with 16 looper pads, keep exact timing on all live recording, add in-sequencer key change (root transposes recorded parts), fix the downbeat hiccup, and make loop length discoverable.

**Architecture:**
- The engine (`seq_engine.py`) moves from "play on step boundaries" to a **sub-step clock**: 96 sub-steps per 16th, 16 per MIDI tick.
- A `poll(now_ms)` call interpolates between clock ticks and fires every event due. Events are grid entries with a signed offset, plus pad notes.
- Pads live in the engine as one shared fixed note pool.
- Firmware (`code.py`) maps keys, knobs, lights and screen onto that.
- The app gains a snap toggle and a Logic recording guide.

**Tech Stack:**
- CircuitPython 10.1.4 on RP2040: `.mpy` via `/tmp/mpy/build.sh`; `array`, `bytearray`, integer `supervisor.ticks_ms`.
- Desktop harness `/tmp/harness` running CPython.
- Playwright web tests in `/tmp/webtest_*.py`.

**Spec:** `/mnt/user-data/outputs/2026-12-11-sequencer-pads-design.md`

## Global Constraints

- All new pattern storage is allocated once at engine construction. Nothing allocates during `poll`, `clock_tick`, `press` or `release`: no lists, dicts, tuples or floats built per event.
- Musical time is integer only: sub-steps and `ticks_ms`. No `time.monotonic()` floats.
- Resolution: `SUB_PER_STEP = 96`, `SUB_PER_TICK = 16`, `TICKS_PER_STEP = 6`.
- Grid offsets are signed bytes in −48…+47 sub-steps. A hit belongs to its nearest step.
- Pad pool: `PAD_POOL = 384` notes × 6 bytes (start u16, length u16, pitch, vel). `PADS = 16`. A pad is 1, 2 or 4 bars. Recording auto-closes at 4 bars.
- Latch threshold: `PAD_HOLD_S = 0.35`.
- Synth sounding table holds 24 notes. When full, the oldest pad note is stolen and gets a note-off.
- Root transpose: `fold(r) = ((r + 6) % 12) - 6`.
  - Stored pitch = played pitch − fold(root at record).
  - Played pitch = stored + fold(current root).
  - Clamp to 0–127. Drums never transpose.
- Snap setting `snap` (default **False**). When True, recorded grid offsets are 0.
- Saved pattern files gain `"v": 2`.
  - Version-1 files load with Bass pitches made root-relative to the root current at load.
  - Old Synth steps become pad 1 (offset 0, length = old Synth bars).
- Firmware version strings become **2.6.0** (`# code.py - Pog Keyboard v2.6.0`, `"fw": "2.6.0"`).
- Back up device files to `backup_v2.0.0/v2.5.4/` before install, and verify every write by md5.

## Review Focus

1. **A pad switched on, off, cleared or stolen mid-chord never leaves a note stuck on.** Expect a note-off for every note-on, including after stop and after a clock timeout. → Task 3 `test_pad_never_leaves_notes_on`
2. **An early hit across the loop wrap** (an offset of −10 on step 0, recorded just before bar 1) plays once per loop, just before the downbeat, never twice and never skipped. → Task 1 `test_negative_offset_on_step0_plays_before_wrap_once`
3. **Logic tempo changes or jittery clock** must not make sub-tick events fire out of order or bunch up. Events within a tick stay in order, and none fire before their tick starts. → Task 1 `test_jittery_external_clock_keeps_order`
4. **Turning the root while notes sound:** a note-off goes to the pitch that was actually turned on, not the newly transposed one. → Task 4 `test_root_change_while_sounding_releases_old_pitch`
5. **Pool full while recording:** the pad closes early with what it has, and other pads keep playing and stay editable (clear frees space). → Task 3 `test_pool_full_closes_pad_and_clear_frees`

---

### Task 1: Sub-step clock and offset playback in the engine

**Files:**
- Modify: `/mnt/user-data/outputs/seq_engine.py`. Covers the transport (`clock_tick`, `run_internal`, `_play_step`), `sounding`, `Track` (offset arrays), and `to_dict` / `from_dict` (offsets).
- Test: `/tmp/harness/t_seq_engine.py`

**Interfaces:**
- Produces:
  - `SeqEngine.clock_tick(now_ms=None) -> bool`. A new step started. `now_ms` feeds the tick-period estimate (exponential average over recent tick gaps). `None` keeps the old behaviour for tests.
  - `SeqEngine.poll(now_ms) -> None`. Fires every event whose time ≤ the interpolated position:
    - position = `pos*96 + tick*16 + min(15, elapsed_since_tick*16 // tick_period)`;
    - it never passes the next tick's start.
  - `SeqEngine.subpos -> int`. The current absolute sub-step, read-only.
  - `Track.offs`. A `bytearray`, two's-complement offsets: drums `STEPS_MAX*DRUM_SOUNDS`, melodic `STEPS_MAX*NOTES_PER_STEP`.
  - `Track.set_offset(step, slot, off)` and `Track.offset(step, slot) -> int` (signed). `slot` = drum sound or note slot index.
  - `sounding`: pitch `bytearray(3*24)` plus `SeqEngine.off_at`, an off-time `array('l', 3*24)` in absolute sub-steps, with `EMPTY` pitch meaning a free slot. Drums and Bass use 16 slots each; Synth uses all 24.
  - Grid playback: an entry at step s with offset o fires at absolute sub-step `stepstart(s) + o`, where a negative o fires in the previous step, including across the loop wrap. Note-off fires at on-time + `length*96`.

- [ ] **Step 1: Write the failing tests** in `t_seq_engine.py` (a new section "Round 2 Task 1"):

```python
def run_to(e, sub, ms_per_tick=20):           # helper: drive clock + poll to an absolute sub-step
    ...                                        # ticks via clock_tick(now), polls every 1 ms of fake time

def test_offset_zero_fires_on_the_tick():
    e, r = eng(); e.tracks[se.DRUMS].set_hit(0, 0, 100); e.start()
    e.clock_tick(0); e.poll(0)
    assert r.ons()[0][2] == e.drum_notes[0]

def test_positive_offset_fires_inside_the_step():
    e, r = eng(); d = e.tracks[se.DRUMS]; d.set_hit(1, 0, 100); d.set_offset(1, 0, 24)   # quarter of a step late
    e.start(); times = run_to(e, 2 * 96, ms_per_tick=20)       # returns {sub: [msgs]} as fired
    assert first_on_sub(times, e.drum_notes[0]) == 96 + 24

def test_negative_offset_on_step0_plays_before_wrap_once():   # Review Focus 2
    e, r = eng(); d = e.tracks[se.DRUMS]; d.set_hit(0, 0, 100); d.set_offset(0, 0, -10)
    e.start(); times = run_to(e, 3 * 16 * 96)                   # three 1-bar loops
    subs = all_on_subs(times, e.drum_notes[0])
    assert subs == [16*96 - 10, 2*16*96 - 10] or subs == [0, 16*96 - 10, 2*16*96 - 10]
    assert len(subs) == len(set(subs))

def test_jittery_external_clock_keeps_order():               # Review Focus 3
    e, r = eng(); b = e.tracks[se.BASS]
    for i, off in enumerate((0, 20, 40, 47)): b.add_note(i, 40 + i, 100, 1); b.set_offset(i, 0, off)
    e.start(); fire_with_jitter(e, steps=6, gaps=[15, 25, 18, 30, 12, 22])
    ons = [m[2] for m in r.ons()]; assert ons == [40, 41, 42, 43]

def test_note_off_uses_absolute_time():
    e, r = eng(); b = e.tracks[se.BASS]; b.add_note(0, 45, 100, 3); b.set_offset(0, 0, 30)
    e.start(); times = run_to(e, 5 * 96)
    assert first_off_sub(times, 45) == 30 + 3 * 96

def test_offsets_roundtrip_dict():
    e, _ = eng(); d = e.tracks[se.DRUMS]; d.set_hit(3, 2, 90); d.set_offset(3, 2, -7)
    e2, _ = eng(); e2.from_dict(e.to_dict()); assert e2.tracks[se.DRUMS].offset(3, 2) == -7

def test_pattern_ram_under_7k():               # replaces test_pattern_ram_under_4k
    e, _ = eng()
    total = sum(len(t.hits) + len(t.notes) + len(t.offs) for t in e.tracks) \
            + len(e.sounding) + len(e.off_at) * 4
    assert total < 7168, total
```

All 30 existing engine tests must keep passing. Update `ticks(e, n)` to call `clock_tick()` then `poll` at the tick start, so offset-0 behaviour is unchanged.

- [ ] **Step 2: Run them and see them fail.**
  Run: `cd /tmp/harness && python3 t_seq_engine.py`
  Expected: the new tests FAIL (`poll`, `set_offset` and `off_at` not defined); the old 30 PASS.

- [ ] **Step 3: Implement the sub-step clock in `seq_engine.py`.**
  - `_play_step` keeps bar-line bookkeeping (armed/recording passes, count-in, step callback).
  - Note-ons and note-offs move into `poll`'s window scan.
  - Scan the steps whose window overlaps (last_fired, target]: the current step and the next one, to catch negative offsets. Keep `self._fired` as the last fired sub-step.
  - `run_internal` calls `clock_tick(now)` and then `poll(now)`.
  - Tick period: internal = `60000 / (bpm*24)` in integer ms; external = average of the last tick gaps, clamped to 5–200 ms.

- [ ] **Step 4: Run all engine tests.**
  Run: `python3 t_seq_engine.py`
  Expected: all PASS (30 old + 7 new).

- [ ] **Step 5: Wire up the firmware.**
  - `code.py` `clock_tick(now)` → `seq.clock_tick(ticks_ms())`.
  - `seq_poll(now)` → `seq.run_internal(t)` and also `seq.poll(t)` with `t = ticks_ms()`.
  - Run `python3 t_seq_fw.py`. Expected: 53/53 PASS.

- [ ] **Step 6: Commit (ledger line).**
  The files aren't in git. Copy them to `/tmp/r2_snap/task1/` and record a ledger line.

---

### Task 2: Exact-feel recording for Drums and Bass, plus the snap setting

**Files:**
- Modify: `seq_engine.py` (`press`, `_finish_length`, `_q`, `undo` log, `to_dict` / `from_dict`).
- Test: `t_seq_engine.py`

**Interfaces:**
- Consumes: `subpos`, `Track.set_offset`, `Track.offset` (Task 1).
- Produces:
  - `SeqEngine.snap: bool` (default False), saved in `to_dict` as `"snap"`.
  - Recording at sub-position p:
    - step = nearest step to p;
    - offset = p − step*96, clamped to −48…+47 (0 if `snap`);
    - Bass length = max(1, round((release_sub − on_sub) / 96)) steps.
  - The skip logic still prevents a live-heard note replaying in the same pass. It is keyed on (track, step, what), as now.

- [ ] **Step 1: Write the failing tests.**

```python
def test_record_keeps_late_offset():
    e, _ = eng(); e.start_internal(0); e.recording = True
    advance_sub(e, 5 * 96 + 30); e.press(se.DRUMS, 0)
    assert e.tracks[se.DRUMS].offset(5, 0) == 30

def test_record_early_hit_belongs_to_next_step():
    e, _ = eng(); e.start_internal(0); e.recording = True
    advance_sub(e, 6 * 96 - 20); e.press(se.BASS, 2)
    st = [s for s in range(16) if e.tracks[se.BASS].has_any(s)]
    assert st == [6] and e.tracks[se.BASS].offset(6, 0) == -20

def test_snap_on_records_zero_offset():
    e, _ = eng(); e.snap = True; e.start_internal(0); e.recording = True
    advance_sub(e, 5 * 96 + 30); e.press(se.DRUMS, 0)
    assert e.tracks[se.DRUMS].offset(5, 0) == 0

def test_early_recorded_hit_not_doubled_this_pass():
    e, r = eng(); e.start_internal(0); e.recording = True
    advance_sub(e, 6 * 96 - 20); e.press(se.DRUMS, 1); e.release(se.DRUMS, 1); r.clear()
    advance_sub(e, 7 * 96)
    assert not [m for m in r.ons() if m[2] == e.drum_notes[1]]

def test_bass_length_from_held_time():
    e, _ = eng(); e.start_internal(0); e.recording = True
    advance_sub(e, 2 * 96); e.press(se.BASS, 0); advance_sub(e, 2 * 96 + 250); e.release(se.BASS, 0)
    assert e.tracks[se.BASS].step_length(2) == 3          # 250 sub ≈ 2.6 steps → 3
```

- [ ] **Step 2:** Run `python3 t_seq_engine.py`. Expected: the 5 new tests FAIL.
- [ ] **Step 3:** Implement as in Interfaces; `_q()` becomes the nearest step computed from `subpos`.
- [ ] **Step 4:** Run the engine and firmware tests. Expected: all PASS.
- [ ] **Step 5:** Snapshot to `/tmp/r2_snap/task2/` and record a ledger line.

---

### Task 3: Synth pads in the engine

**Files:**
- Modify: `seq_engine.py`. Add a `PadBank` class; `SeqEngine` gains `pads`. Remove `SYNTH` from grid playback, but keep the Synth `Track` for channel and kind.
- Test: `t_seq_engine.py`

**Interfaces:**
- Consumes: `subpos`, `poll`, the sounding table with stealing (Task 1).
- Produces (all on `SeqEngine`, Synth channel):
  - **State.** `PAD_EMPTY, PAD_ARMED, PAD_REC, PAD_OFF, PAD_ON = 0..4`. `pad_state(i) -> int`, `pad_bars(i) -> int`, `pad_momentary(i) -> bool`. `pool_used() -> int` (notes used of `PAD_POOL`).
  - **`pad_arm(i, now_ms) -> None`.**
    - Empty pad: becomes ARMED.
    - Another pad RECording: that pad is closed first (rounded up), then this one is armed.
    - Not playing: the internal clock starts at the first note played into it, not at arm time.
  - **Recording.** `pad_note_on(key_pitch, vel)` and `pad_note_off(key_pitch)` are called by `press` / `release` on the SYNTH track.
    - Notes are heard live.
    - If a pad is ARMED, the first note-on makes it REC. Its anchor bar = the bar containing the note, or the next bar if the note is within 48 sub-steps before that bar line.
    - Notes are stored at time = sub-position − anchor start, which may be slightly negative for an early first note; store them as `pad_len_sub - x` wrapped.
    - Length runs to note-off.
  - **`pad_close(i) -> None`.** bars = smallest of 1/2/4 ≥ elapsed bars. Notes still held get their length to close time. The pad becomes ON.
  - **Auto-close.** After 4 bars elapsed, or when the pool is full: the pad becomes ON with what it has, and `pool_full_flag` is set (the firmware reads and clears it).
  - **`pad_set(i, on: bool) -> None`.** Instant. Pad position = `(subpos - anchor_sub) mod (bars*16*96)`. On switch-on, notes whose span covers the position start now and end at their recorded end. On switch-off, its sounding notes get note-offs immediately.
  - **`pad_clear(i) -> None`.** Stops the pad's notes, compacts the pool, and the pad becomes EMPTY.
  - **Sounding.** Each Synth sounding slot remembers its pad index (`bytearray(24)`, 255 = live key). Stealing takes the oldest pad slot.
  - **Undo.** `undo()` on Synth clears the pad recorded most recently (tracked as `last_pad`).
  - **`to_dict`** gains `"pads": [[bars, anchor_mod, state_on, [[start, len, pitch, vel], ...]], ...]` for the 16 pads.
  - **`from_dict`** reads `"pads"`. If `"synth"` (version 1) is present instead, its steps become pad 1: start = step*96, len = length*96, bars = old Synth bars, ON.

- [ ] **Step 1: Write the failing tests.**

```python
def test_pad_records_from_first_note_and_rounds_up():
    e, r = eng(); e.start_internal(0); e.pad_arm(0, 0)
    advance_sub(e, 4*96); e.press(se.SYNTH, 0); advance_sub(e, 4*96 + 20*96); e.release(se.SYNTH, 0)
    advance_sub(e, 16*96 + 3*16*96 // 2); e.pad_close(0)        # ~2.5 bars after anchor → 4
    assert e.pad_state(0) == se.PAD_ON and e.pad_bars(0) == 4

def test_pad_auto_closes_at_4_bars():
    e, _ = eng(); e.start_internal(0); e.pad_arm(0, 0); e.press(se.SYNTH, 0)
    advance_sub(e, 5 * 16 * 96)
    assert e.pad_state(0) == se.PAD_ON and e.pad_bars(0) == 4

def test_pad_keeps_exact_timing_on_replay():
    e, r = eng(); e.start_internal(0); e.pad_arm(0, 0)
    advance_sub(e, 37); e.press(se.SYNTH, 2); advance_sub(e, 300); e.release(se.SYNTH, 2)
    advance_sub(e, 16*96 - 10); e.pad_close(0); r.clear(); times = run_to(e, 2*16*96)
    assert first_on_sub(times, e._pitch_fn(se.SYNTH, 2)) == 16*96 + 37

def test_two_pads_stack():
    ...  # record pad 0 (one chord) and pad 1 (another), both ON → both chords sound in the next loop

def test_pad_switch_on_mid_chord_starts_held_notes():
    ...  # pad has a chord held 0..16*96; pad_set(0, False) then at sub 8*96 pad_set(0, True)
         # → the chord's note-ons fire at 8*96 and note-offs at the bar end

def test_pad_never_leaves_notes_on():                       # Review Focus 1
    ...  # random sequence of pad_set / pad_clear / stop / steal with 3 pads of 4-note chords;
         # assert every pitch's on count == off count at the end (after stop())

def test_pool_full_closes_pad_and_clear_frees():           # Review Focus 5
    ...  # fill to PAD_POOL; the recording pad is ON with PAD_POOL notes total, pool_full_flag set;
         # pad_clear(other) lowers pool_used(), and a new recording then stores notes

def test_second_arm_closes_first():
    ...  # pad 0 REC, pad_arm(1) → pad 0 ON (bars rounded), pad 1 ARMED

def test_latched_pads_survive_stop_start():
    ...  # pad 0 ON; stop() → all pad notes off; start_internal → pad 0 still ON and plays in the first loop

def test_undo_clears_last_recorded_pad():
    ...

def test_pads_roundtrip_and_v1_synth_becomes_pad1():
    ...  # to_dict/from_dict equality; a v1 dict with "synth": [[4, 60, 100, 2]] and bars [1,1,2]
         # → pad 0 ON, bars 2, one note start 4*96 len 2*96
```

- [ ] **Step 2:** Run `python3 t_seq_engine.py`. Expected: the new pad tests FAIL.
- [ ] **Step 3:** Implement `PadBank`.
  - Pool: `array('H')` for start and len, plus `bytearray` for pitch and vel.
  - Per pad: first index, count, bars, anchor, state.
  - Per active pad, a cursor (next note index) that resets on the pad's loop wrap.
  - Compaction on clear moves later pads' slices down.
- [ ] **Step 4:** Run engine and firmware tests. Expected: all PASS.
- [ ] **Step 5:** Snapshot to `/tmp/r2_snap/task3/` and record a ledger line.

---

### Task 4: Root-relative pitch storage and transpose

**Files:**
- Modify: `seq_engine.py` (Bass storage, pad pitches, `transpose`, `to_dict` / `from_dict` `"v": 2`)
- Modify: `code.py` (`fold`, `seq.set_transpose`)
- Test: `t_seq_engine.py`, `t_seq_fw.py`

**Interfaces:**
- Produces:
  - `SeqEngine.set_transpose(semis: int)`, where `semis = fold(root)`.
  - Recording stores pitch − transpose. Playback sends stored + transpose, clamped 0–127.
  - The sounding table stores the **sent** pitch, so note-offs match.
  - `code.py`: `fold(r) -> int` and `seq_root_changed()`, which calls `seq.set_transpose(fold(current_root_index))`. It runs whenever `current_root_index` changes, in any mode.
  - `from_dict` without `"v"` is version 1: each Bass pitch becomes pitch − current transpose.

- [ ] **Step 1: Write the failing tests.**

```python
def test_root_change_transposes_bass_and_pads_not_drums():
    ...  # record bass note 45 + pad note 60 + drum; set_transpose(2) → replay sends 47, 62, drum unchanged

def test_root_change_while_sounding_releases_old_pitch():   # Review Focus 4
    e, r = eng(); b = e.tracks[se.BASS]; b.add_note(0, 45, 100, 4); e.start(); run_to(e, 96)
    e.set_transpose(3); run_to(e, 5 * 96)
    assert (0x80, b.ch, 45, 0) in r.offs()          # the note that was turned on is the one turned off
    assert (0x80, b.ch, 48, 0) not in r.offs()      # no stray off for the transposed pitch

def test_fold_wraps_at_tritone():
    g = boot(); f = g['fold']
    assert [f(r) for r in range(12)] == [0, 1, 2, 3, 4, 5, -6, -5, -4, -3, -2, -1]

def test_v1_pattern_loads_without_moving():
    ...  # current root D (transpose 2); load v1 {"bass": [[0, 50, 100, 1]]} → plays 50
```

- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement as in Interfaces.
- [ ] **Step 4:** Run all harness tests. Expected: PASS.
- [ ] **Step 5:** Snapshot to `/tmp/r2_snap/task4/` and record a ledger line.

---

### Task 5: Sequencer-mode controls, lights and screen

**Files:**
- Modify: `code.py`. Covers `seq_key`, `seq_color`, `seq_release_keys`, `seq_ui_poll`, the encoder section around lines 2281–2370, and the SEQ screen around line 2950.
- Test: `t_seq_fw.py`

**Interfaces:**
- Consumes: the pad API (Task 3), `seq_root_changed` (Task 4).
- Produces:
  - **Synth selected, step area keys.**
    - Down on an EMPTY pad → `pad_arm`.
    - Down on an ARMED or REC pad → `pad_close`.
    - Down on an OFF pad → `pad_set(i, True)`, with the press time remembered. Up before `PAD_HOLD_S` → stays ON (latched); up after → `pad_set(i, False)`.
    - Down on an ON (latched) pad: nothing happens. Up before `PAD_HOLD_S` → `pad_set(i, False)`.
    - Holding a pad and tapping ▶/■ → `pad_clear(i)`.
  - **Lights:**
    - empty `(6,6,6)`
    - armed: Synth colour blinking at 2 Hz
    - rec: blinking at 6 Hz
    - off: Synth colour ×0.2
    - on: Synth colour full, with a white flash on the pad's loop start
  - **Knob gestures:**
    - Left knob held + turn → root ±1 (any track), calling `seq_root_changed()`.
    - Track key held + left knob held + turn → scale ±1.
    - Left turn without holding → octave, as now.
  - **Screen:**
    - The SEQ header always shows the key, e.g. `"D Dor"`.
    - A key-change popup shows for 1.5 s.
    - While a track key is held: on Drums/Bass, `"turn > len 1 2 4"` and `"tap > clear"`; on Synth, `"pads set own len"`.
    - `"pad memory full"` shows for 2 s when `seq.pool_full_flag`.
  - **Starting from stopped:** a pad armed while stopped starts the internal clock at the first note (handled in the engine). The firmware sets engagement the same way ▶/■ does.

- [ ] **Step 1: Write the failing tests** with the existing helpers `seq_mode`, `down`, `up`, `turn` and `KEY(row, col)`:

```python
def test_synth_tap_empty_pad_arms(): ...            # select Synth, tap KEY(0,0) → pad_state(0)==PAD_ARMED, LED blinking colour
def test_tap_latches_hold_is_momentary(): ...       # recorded pad: tap → ON after up; down, sleep 0.5 (fake time), up → OFF
def test_tap_on_latched_pad_turns_off(): ...
def test_hold_pad_tap_play_clears_pad(): ...
def test_hold_left_knob_turn_changes_root_and_transposes(): ...   # root C→D, seq.transpose==2, screen shows "D"
def test_track_key_plus_left_hold_turn_changes_scale(): ...
def test_track_hold_shows_length_hint_on_drums_and_pad_hint_on_synth(): ...  # render to stub buffer, find text
def test_pool_full_message_shown(): ...
def test_arm_pad_while_stopped_starts_on_first_note(): ...
```

- [ ] **Step 2:** Run `python3 t_seq_fw.py`. Expected: the new tests FAIL.
- [ ] **Step 3:** Implement as in Interfaces. Remove the old Synth step-entry branch from `seq_key`; Drums and Bass step entry stay unchanged.
- [ ] **Step 4:** Run all harness suites: `t_seq_fw`, `t_seq_engine`, `run`, `t3`, `t_sched`, `t_gfx`, `t_midi`, `t_launch`. Expected: all PASS. The one known-bad `run.py` assertion ("smart B chord label") is unchanged.
- [ ] **Step 5:** Snapshot to `/tmp/r2_snap/task5/` and record a ledger line.

---

### Task 6: Downbeat redraw fix

**Files:**
- Modify: `code.py` (`seq_on_step`, the redraw gate near line 3060).
- Test: `t_seq_fw.py`

**Interfaces:**
- Produces:
  - `seq_on_step(pos)` no longer sets `seq_redraw_ok` at `pos % 16 == 0`.
  - Instead it records `seq_bar_redraw_at = pos*96 + 16`, one tick after the downbeat.
  - The main loop allows a redraw once `seq.subpos >= seq_bar_redraw_at` and the step's events have been fired (`seq.subpos` has passed it in `poll`).
  - A harness helper `render_step_cost()` reports the largest single `render_frame` step in host time, as a regression guard: the step count must not drop.

- [ ] **Step 1: Write the failing tests.**

```python
def test_no_redraw_starts_on_the_downbeat_tick(): ...   # playing in SEQ; at the tick where pos%16==0, screen_may_update()==False;
                                                        # 1 tick later (after poll) it is True
def test_downbeat_notes_sent_before_any_render_step(): ...  # instrument oled_job steps + seq_send; on bar line, all note-ons precede the first render step
```

- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement as in Interfaces.
- [ ] **Step 4:** Run all suites. Expected: PASS.
- [ ] **Step 5:** Snapshot to `/tmp/r2_snap/task6/` and record a ledger line.

---

### Task 7: App, with the snap toggle, pad memory and Logic guide

**Files:**
- Modify: `/mnt/user-data/outputs/index.html` (Sequencer settings panel, `set_seq` payload, `applyDeviceState`, Logic setup guide)
- Modify: `code.py` (`set_seq` accepts `"snap"`; the state `seq` block adds `"snap"`, `"pool": [used, PAD_POOL]`)
- Test: `/tmp/webtest_seq.py` (extend), `t_seq_fw.py`

**Interfaces:**
- Produces:
  - Checkbox `#seqSnap`, labelled "Snap recordings to 1/16", default unchecked, sent as `set_seq {snap: bool}`.
  - The sync log shows `"pads: N/384 notes"` when `seq.pool` is present.
  - A guide section titled **"Record the sequencer into Logic"** with three steps:
    1. Record-arm the Drums, Bass and Synth tracks (MIDI channels as set above).
    2. In File › Project Settings › Recording, turn on "Auto demix by channel if multitrack recording".
    3. Press Record while the sequencer plays; each part lands on its own track.

- [ ] **Step 1: Write the failing tests.**
  - `t_seq_fw.py`: `test_set_seq_snap_roundtrips_in_state`.
  - `webtest_seq.py`: the checkbox exists, unchecked by default; toggling it sends `{cmd:'set_seq', ... snap:true}`; a state with `seq.pool=[12,384]` logs "12/384"; the guide contains "Auto demix by channel".
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement as in Interfaces.
- [ ] **Step 4:** Run all web tests (`webtest_seq`, `webtest_stream`, `webtest_push`, `webtest_lossy`, `webtest2`, `webtest3`) and `t_seq_fw`. Expected: PASS.
- [ ] **Step 5:** Snapshot to `/tmp/r2_snap/task7/` and record a ledger line.

---

### Task 8: Build, memory check, install

**Files:**
- Build: `/tmp/mpy/build.sh`, producing `voyager_fw.mpy` and `seq_engine.mpy`
- Device: `/Volumes/CIRCUITPY`; app `docs/index.html`; docs `docs/design/`

- [ ] **Step 1:** Run `bash /tmp/mpy/build.sh`. Expected: both `.mpy` files have header `43 06 00 1f`, and `strings voyager_fw.mpy | grep 2.6.0` matches.
- [ ] **Step 2:** Run the full harness and web suites one last time. Expected: all PASS.
- [ ] **Step 3:** With the drive visible:
  1. Back up the device `voyager_fw.mpy`, `seq_engine.mpy`, `source/*.py` and `seq/pattern.json` to `backup_v2.0.0/v2.5.4/`.
  2. Commit `seq_engine.mpy` and the sources, then `voyager_fw.mpy`, then `docs/index.html`, then the plan and design docs.
  3. Verify md5s.
- [ ] **Step 4:** Guy's device check.
  - Expected: free memory reported after connect is ≥ 12 KB.
  - Pads record and loop.
  - No hiccup on the downbeat while the screen is visible.
  - If free memory is under 12 KB: lower `PAD_POOL` to 256, rebuild, and record a ledger ruling.
