# Voyager Round 3 (Sample Pads + Pad Sessions) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the Synth pads into instantly-triggered sample pads (tap = once, hold = gate, held past the end = loop, double tap = latch), and add Synth sessions that record and replay pad hits over Drums/Bass.

**Architecture:**
- In `seq_engine.py`, round 2's bar-locked pad playback is replaced by per-pad **voices**. A voice starts at a press and steps through its pad's notes, and it exposes its next event time to the existing event-to-event scheduler.
- A fixed **hit pool** stores session hits (pad, press time, end), replayed by that same scheduler.
- `code.py` maps keys, lights and screen onto the engine API. The app shows the new counts.

**Tech Stack:**
- CircuitPython 10.1.4 on RP2040, built to `.mpy` with `/tmp/mpy/build.sh`.
- Desktop harness: `/tmp/harness` (`t_seq_engine.py`, `t_seq_fw.py`).
- Playwright web tests in `/tmp/webtest_*.py`.

**Spec:** `/mnt/user-data/outputs/2026-12-11-sample-pads-design.md`. Round 2 (`2026-12-11-sequencer-pads-design.md`) still governs everything outside Synth pads.

## Global Constraints

- **No allocation and integer time only** in `poll`, `clock_tick`, `_fire_to`, `press`, `release` and the new `pad_*` voice calls. Keep the round-2 event-to-event scheduler, the shared `_dirty` flag and the `_due` fast path.
- **CPU:** `test_playback_cpu_budget` must still pass, and a new variant with 16 voices plus a full hit pool must stay under 90,000 ops/s.
- **Constants:**
  - `PAD_TAP_S = 0.35` (firmware): release before this = tap.
  - `PAD_DOUBLE_S = 0.3` (firmware): second press within this after a tap's release = latch.
  - `HITS = 128`.
  - `TAP_END = 0xFFFF`, `LATCH_END = 0xFFFE`.
  - Pad phrase length is in sub-steps, from 1 step (96) up to 4 bars (6144); recording auto-closes at 4 bars.
- **Pad states:** `PAD_EMPTY, PAD_ARMED, PAD_REC, PAD_READY = 0, 1, 2, 3`. Voice modes: `V_IDLE, V_ONCE, V_HELD, V_LATCH = 0, 1, 2, 3`.
- **Pattern files:** `"v": 3`. Pads are saved as `[length_sub, [[start, len, pitch, vel], …]]` or `null`; the session as `"hits": [[pad, on, end], …]`.
  - **v2 pads** `[bars, anchor, on, notes]` load as `length = bars*1536`; on/anchor are dropped.
  - **v1 `"synth"`** steps still become pad 1.
- **Firmware version** `2.7.0`.
- **Install:** back up to `backup_v2.0.0/v2.6.0/` first and verify every write by md5.

## Review Focus

1. **No voice event ever leaves a note stuck on:** restart, gate cut, stop, unlatch, steal, Stop, Logic jump, or a replayed hit on a live voice. → Task 2 `test_voices_and_hits_never_leave_notes_on`
2. **A session hit pressed near the loop's end and released after the wrap** replays as one gate spanning the wrap. → Task 2 `test_hit_release_across_loop_wrap`
3. **A double tap during session recording** records one hit ending `LATCH`, not two hits. → Task 2 `test_double_tap_records_one_latch_hit`
4. **Hits on a cleared or empty pad** play silence and don't crash; once the pad is re-recorded they play the new phrase. → Task 2 `test_hits_follow_rerecorded_pad`
5. **CPU with 16 voices plus a full hit pool** stays within budget. → Task 2 `test_cpu_budget_with_hits_and_voices`

---

### Task 1: Pad voices and free-length pads in the engine

**Files:**
- Modify: `/mnt/user-data/outputs/seq_engine.py`. Covers the pad section; `_fire_at` pad block; `_pads_resync`; `_np_update`; `to_dict` / `_pads_load`; and `stop` / `start` / `continue_at` / `join` / `start_internal`.
- Test: `/tmp/harness/t_seq_engine.py`. Replace the round-2 pad tests whose behaviour the spec removes (bar rounding, latch-on-switch, mid-loop join, pad_set); keep stuck-note, pool-full, early-chord, transpose and persistence intent.

**Interfaces:**
- **Produces:**
  - `pad_state(i) -> int`, `pad_length(i) -> int` (sub-steps), `pool_used() -> int`.
  - `pad_arm(i)`, `pad_close(i)`, `pad_clear(i)`, `pad_undo() -> bool`.
  - `pad_close`: length = now − first-note time, clamped to 96…6144. Notes keep their offsets from the first note; nothing is rounded or wrapped.
  - Voice calls:
    - `pad_press(i, now_ms=None)` starts or restarts the voice from the top (mode `V_HELD`).
    - `pad_release(i, tap: bool, now_ms=None)`: a tap → `V_ONCE` (plays to the end); not a tap → the voice stops now (gate).
    - `pad_latch(i)` → `V_LATCH` with no restart.
    - `pad_stop(i)` → voice idle and its notes off.
    - `pad_sounding(i) -> bool`, `pad_latched(i) -> bool`.
  - At the phrase end, `V_ONCE` goes idle; `V_HELD` and `V_LATCH` loop from the top.
  - Every transport start, stop or jump calls `pad_stop` on every pad.
  - `pads_changed: bool` is set whenever any voice starts or stops (the firmware clears it).
  - `press(SYNTH, key)` still fills an armed or recording pad (no bar anchor now: the first note is time 0).

- [ ] **Step 1: Write the failing tests** (section "Round 3 Task 1"; reuse the `pads()`, `capture`, `ons_of`, `advance_sub` and `BAR` helpers):

```python
def rec_phrase(e, i, notes, close_at):          # notes: [(on_sub, off_sub, key)] absolute
    ...                                          # pad_arm, play, advance_sub(close_at), pad_close(i)

def test_pad_length_is_exact_from_first_note():
    e,_ = pads(); rec_phrase(e, 0, [(100, 400, 0)], 100 + 1000)
    assert e.pad_state(0) == se.PAD_READY and e.pad_length(0) == 1000

def test_press_plays_instantly_from_top():
    e,_ = pads(); rec_phrase(e, 0, [(100, 400, 0), (300, 500, 2)], 1100)
    advance_sub(e, 2000); cap = capture(e); e.pad_press(0)
    assert ons_of(cap)[0] == (2000, 60)                  # first note offset 0 -> now
    advance_sub(e, 2300); assert (2200, 62) in ons_of(cap)

def test_tap_plays_whole_phrase_once():
    ...  # press then release(tap=True) after 50 sub; both notes play; nothing after length

def test_hold_release_cuts_off():
    ...  # press, release(tap=False) at +150: note-off for 60 at +150, 62 never starts

def test_hold_past_end_loops():
    ...  # press, keep held 2.5x length: note 60 starts at +0, +1000, +2000

def test_double_tap_latch_keeps_playing_without_restart():
    ...  # press, release(tap) at +40, latch at +80: no second note-on at +80; loops at +1000, +2000

def test_tap_on_latched_stops():
    ...  # latched, pad_stop -> note-offs now, no more ons

def test_restart_while_sounding_sends_offs_first():
    ...  # press, press again at +150: off(60) before on(60) at +150

def test_stop_and_logic_start_stop_all_voices():
    ...  # latched voice; stop() -> offs, pad_sounding False; same for start()

def test_v2_pads_load_with_bar_length():
    e,_ = eng(); e.from_dict({"v": 2, "bars": [1,1,2], "pads": [[2, 0, True, [[40, 300, 60, 100]]]] + [None]*15})
    assert e.pad_state(0) == se.PAD_READY and e.pad_length(0) == 2 * BAR and not e.pad_sounding(0)

def test_v3_roundtrip():
    ...  # to_dict()["v"] == 3, pads[0] == [length, [[0, len, pitch, vel]]]
```

- [ ] **Step 2:** Run `cd /tmp/harness && python3 t_seq_engine.py`. Expected: the new tests FAIL (`pad_press` undefined).
- [ ] **Step 3: Implement** as in Interfaces.
  - Per-pad voice arrays: `v_mode` bytearray, `v_start` array('l'), plus the existing `pad_cur` / `pad_next`.
  - `pad_next` = the next note time, or the phrase end (`v_start + length`) once the cursor reaches the end, so the scheduler handles the end/loop.
- [ ] **Step 4:** Run the engine and firmware tests. Expected: engine all PASS. The firmware pad tests from round 2 that Task 3 rewrites may fail; list them in the ledger.
- [ ] **Step 5:** Snapshot `/tmp/r3_snap/task1/` and record a ledger line.

---

### Task 2: Session hits (record, replay, undo, clear)

**Files:**
- Modify: `seq_engine.py`
- Test: `t_seq_engine.py`

**Interfaces:**
- **Consumes:** the voice calls (Task 1).
- **Produces:**
  - `hits_used() -> int`, `hits_clear()`, `hits_undo() -> bool`, `hits_full_flag: bool`.
  - **Session loop:** `L = tracks[SYNTH].bars * 1536`, aligned to absolute sub-step 0, like Drums/Bass.
  - **Recording** happens when `recording and rec_track == SYNTH`:
    - `pad_press` adds a hit `(pad, on = now % L, end = pending)`.
    - `pad_release(tap=True)` sets end = `TAP_END`; `tap=False` sets end = `now % L`.
    - `pad_latch` changes that pad's pending/TAP hit to `LATCH_END` (no new hit).
    - A pass end with a still-latched voice keeps `LATCH_END`.
    - `pad_stop` of a voice latched in this pass sets end = `now % L`.
  - **Replay:** at `rel == on`, `pad_press` the pad (unless its hit is `LATCH_END` and the pad is already latched).
    - `TAP_END` → `V_ONCE`. `LATCH_END` → `V_LATCH`.
    - Otherwise a pending release at the absolute time of `end`; if `end <= on`, it lands in the next loop.
  - **Pass and undo:** hits carry the pass number they were recorded in; `hits_undo` removes the latest pass's hits.
  - **Pool full** (`HITS`): no new hits, and `hits_full_flag` is set.
  - **Saving:** `to_dict` / `from_dict` include `"hits"`.

- [ ] **Step 1: Write the failing tests:**

```python
def test_session_records_and_replays_tap_hit():
    ...  # arm recording on SYNTH at bar 0; tap pad 0 at 300; next loop (L=1 bar) the phrase starts at BAR+300

def test_session_replays_gate_length():
    ...  # press at 300, release(tap=False) at 500 -> next loop: note-off at BAR+500

def test_hit_release_across_loop_wrap():            # Review Focus 2
    ...  # press at BAR-100, release(tap=False) at BAR+150 -> replay: on at 2*BAR-100, off at 2*BAR+150

def test_double_tap_records_one_latch_hit():         # Review Focus 3
    ...  # press, release(tap) , latch -> hits_used()==1 and end == LATCH_END

def test_latched_hit_doesnt_retrigger_on_replay():
    ...  # latch recorded at 300, never stopped; next loop at BAR+300: no new note-on for its first note

def test_hits_undo_removes_last_pass_only():
    ...

def test_hits_clear_keeps_pads():
    ...

def test_hits_pool_full_flag():
    ...  # se.HITS patched to 3; 4th press not recorded, flag set, still sounds live

def test_hits_follow_rerecorded_pad():               # Review Focus 4
    ...  # hit on pad 0; pad_clear(0) -> replay silent, no error; record pad 0 again -> replay plays new pitch

def test_voices_and_hits_never_leave_notes_on():     # Review Focus 1
    ...  # seeded random: press/release/latch/stop/clear/stop()/start_internal over 4 pads with hits replaying; on/off counts balance; sounding empty after stop()

def test_cpu_budget_with_hits_and_voices():          # Review Focus 5
    ...  # 16 pads READY, 16 latched voices, HITS hits spread over 1 bar; opcode count < 90000/s

def test_hits_roundtrip_dict():
    ...
```

- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3: Implement.**
  - Hit pool: `h_pad` bytearray, `h_on` / `h_end` array('H'), `h_pass` bytearray, kept sorted by `h_on`.
  - Scheduler: a `_hn` next-hit time with a hit cursor, reset on loop wrap and transport jumps.
  - Per-pad pending release: `v_rel_at` array('l'), BIG = none, included in `pad_next`.
- [ ] **Step 4:** Run the engine tests. Expected: all PASS.
- [ ] **Step 5:** Snapshot `/tmp/r3_snap/task2/` and record a ledger line.

---

### Task 3: Firmware controls, lights and screen

**Files:**
- Modify: `/mnt/user-data/outputs/code.py`. Covers `seq_key` (Synth pads branch); `seq_pad_release`; `seq_release_keys`; `seq_color` (Synth); `seq_ui_poll`; the encoders (Synth length, left click); `draw_seq`; and the version → 2.7.0.
- Test: `/tmp/harness/t_seq_fw.py`. Rewrite the round-2 pad UI tests to round-3 behaviour.

**Interfaces:**
- **Consumes:** Task 1 and 2 APIs.
- **Produces:**
  - **Pad key down** (Synth selected), first match wins:
    1. Synth track key held → `pad_clear(i)`.
    2. `EMPTY` → `pad_arm`.
    3. `ARMED` / `REC` → `pad_close`.
    4. `READY` and latched → `pad_stop`.
    5. `READY` with a tap released < `PAD_DOUBLE_S` ago → `pad_latch`.
    6. `READY` → `pad_press(i, ticks_ms())`, after `seq_begin(now, False)` if the sequencer is stopped.
  - **Pad key up** after a press → `pad_release(i, held < PAD_TAP_S, ticks_ms())`, and remember the release time if it was a tap.
  - **Other keys:**
    - Synth key held + ▶/■ → `hits_clear()`.
    - Synth key held + right turn → Synth bars 1/2/4.
    - Left click on Synth → `hits_undo()`.
  - **Lights:** follow the spec table. A drone pulses with `(time.monotonic()*2)%2<1` between full and a white-tinted mix. The timer refresh runs only while a pad is armed or latched; `seq.pads_changed` triggers a one-off refresh.
  - **Screen:**
    - The Synth page shows `pads N/384` and `hits N/128`.
    - The Synth key hint shows `turn>len 1 2 4` / `tap pad>clr` / `tap>clr hits`.
    - `hits full` pops up when `hits_full_flag` is set.

- [ ] **Step 1: Write the failing tests:**

```python
def test_tap_pad_plays_once(): ...                 # down/up quickly -> pad_sounding until phrase end
def test_hold_pad_gates(): ...                     # down, fake 0.5 s, up -> pad_sounding False now
def test_double_tap_latches_and_tap_stops(): ...
def test_hit_while_stopped_starts_sequencer(): ...
def test_synth_key_plus_pad_clears_pad(): ...
def test_synth_key_plus_play_clears_hits_not_pads(): ...
def test_synth_key_plus_right_turn_sets_session_length(): ...
def test_left_click_on_synth_undoes_hits(): ...
def test_pad_lights_follow_states(): ...           # empty grey, armed blink, rec red, ready dim, sounding full
def test_no_timer_refresh_unless_armed_or_latched(): ...
def test_synth_screen_shows_pads_and_hits(): ...
def test_hits_full_popup(): ...
```

- [ ] **Step 2:** Run `python3 t_seq_fw.py`. Expected: the new tests FAIL.
- [ ] **Step 3:** Implement as in Interfaces.
- [ ] **Step 4:** Run all harness suites (`t_seq_fw`, `t_seq_engine`, `run`, `t3`, `t_sched`, `t_midi`, `t_launch`, `t_gfx`). Expected: all PASS, apart from the known-bad `run.py` chord-label assertion.
- [ ] **Step 5:** Snapshot `/tmp/r3_snap/task3/` and record a ledger line.

---

### Task 4: App and state

**Files:**
- Modify: `index.html` (Sequencer panel text, loop-length hint, sync log)
- Modify: `code.py` (state `seq` block adds `"hits": [used, HITS]`)
- Test: `/tmp/webtest_seq.py`, `t_seq_fw.py`

**Interfaces:**
- **Produces:**
  - `state.seq.hits = [used, 128]`.
  - The sync log ends with `· pads N/384 notes · hits M/128` when present.
  - The panel hint describes tap / hold / double tap and "hold ▶/■ with Synth selected to record a pad session".
  - The loop-length hint lists Synth session bars.

- [ ] **Step 1: Write the failing tests.**
  - `test_state_reports_hits` in `t_seq_fw.py`.
  - In webtest_seq: `seq.hits=[5,128]` gives a log containing `hits 5/128`, and the panel contains "double tap".
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run all web tests and `t_seq_fw`. Expected: PASS.
- [ ] **Step 5:** Snapshot and record a ledger line.

---

### Task 5: Build, final review, install

- [ ] **Step 1:** Run `bash /tmp/mpy/build.sh`. Expected: header `43 06 00 1f` and version `2.7.0` in `voyager_fw.mpy`.
- [ ] **Step 2:** Run every suite. Expected: all PASS.
- [ ] **Step 3:** Fresh-reviewer pass over the diff against `/tmp/r3_snap/base`, then one fix pass (each fix RED→GREEN).
- [ ] **Step 4:**
  1. Back up the device to `backup_v2.0.0/v2.6.0/`.
  2. Commit `seq_engine.mpy` + sources, then `voyager_fw.mpy`, then `docs/index.html`, plus the plan, design and build log to `docs/design/`.
  3. Verify md5s.
