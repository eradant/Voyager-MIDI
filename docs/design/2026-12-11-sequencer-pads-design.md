# Voyager sequencer, round 2: Synth pads, exact feel, and the rough edges

Date: 2026-12-11 · Status: draft for Guy's approval (open question resolved) · Builds on `2026-12-09-sequencer-design.md`

## Intent

Guy records into the sequencer by **playing**: holding chords, hitting drums and bass by feel. The
first version fights that in three ways:

- Everything snaps to 1/16, so live takes lose their feel.
- Synth is a step grid, but he plays Synth as held chords. A held chord *is* the layer.
- Catching the right step at the right moment is fiddly.

There are also rough edges: a hiccup on the downbeat, a loop-length control nobody can find, and
no way to change key without leaving the sequencer.

**Success:** he holds a chord, it becomes a loop, and it sounds the way he played it. He can stack
and drop layers live. Drums and Bass keep his groove. He never has to aim at a step.

## Goals

1. **Synth becomes 16 looper pads**, replacing its step grid. Each pad records a free-timed phrase
   and can be latched on/off or played momentarily. Any number play at once.
2. **Exact feel for every live recording.** Pads, Drums and Bass keep where the note actually
   landed, not the nearest 1/16.
3. **Change key and scale without leaving sequencer mode.**
4. **Fix the downbeat hiccup.**
5. **Make loop length discoverable** for Drums and Bass.
6. **Getting parts into Logic is documented** in the app's Logic guide; it needs no new firmware.

## Non-goals

- Overdubbing into a recorded pad. To change a pad, clear it and record again.
- Pads on Drums or Bass. Their step grids stay as they are.
- Editing notes inside a pad on the keyboard. Pads are recorded, not edited.
- Driving Logic's Live Loops, or a "print to Logic" button (both rejected; see Approaches).
- Swing or groove templates.

## Anti-goals (a failure even if it technically works)

- Any added timing wobble. A recording that keeps his feel but plays back late or jittery is worse
  than 1/16 snapping.
- Notes cut off or stuck on when pads start, stop, or are cleared mid-chord.
- Running out of memory and going dark or losing the pattern. A full note pool must be a visible,
  recoverable state.
- New gestures that collide with existing ones and fire by accident.

## Constraints

- Feather RP2040, CircuitPython 10.1.4, firmware precompiled to `.mpy`.
  - Free RAM is tight: a few tens of KB at runtime, reported in the app as "KB free".
  - New storage must be **fixed-size buffers allocated at startup**. Nothing may allocate while
    playing.
- The clock is either Logic's MIDI clock (24 ticks per beat, 6 per 16th step) or the internal
  tempo, which runs on integer `ticks_ms`.
  - Exact feel means timing **finer than a clock tick**: one tick is about 21 ms at 120 BPM, which
    is audible as quantising.
  - The real floor is the key scan plus main-loop jitter, a few ms. The design targets about
    1–2 ms storage resolution and treats the loop as the limit.
- The OLED must never delay notes. Redraws run in small steps between notes, and the main loop
  can only be as tight as its slowest step.
- Existing saved patterns (`/seq/pattern.json`) must still load.

## Approaches considered

1. **Pads live on the keyboard (chosen).**
   - Voyager stores pads in a shared fixed pool and plays them from its own clock, like Drums and
     Bass.
   - It works without Logic, and Logic still receives every note on the Synth channel.
   - Cost: a few KB of RAM and a pool limit.
2. **Pads drive Logic's Live Loops.**
   - No memory limit, and pads become real Logic regions.
   - Rejected: Logic controls Live Loops cells properly only from controllers it officially
     supports (needs verifying), and the Synth pads would be dead without Logic.
3. **Imitate a Launchpad so Logic accepts Voyager.**
   - Rejected: fragile across Logic updates, and has option 2's standalone problem.

Guy picked 1. For pad length he picked **looper-style** over fixed length (Push/Launchpad style)
and over after-the-fact capture (Ableton Capture MIDI / Logic Capture Recording).

## Decided with Guy

### Synth pads

- **Layout.** In sequencer mode with Synth selected, the 4×4 step area becomes 16 pads, the
  right-hand 2×4 note keys play as now, and column 4 keeps Drums / Bass / Synth / ▶■.
- **Recording.**
  1. Tap an empty pad to arm it. It blinks.
  2. Recording starts with the first note played. That note picks the pad's first bar; it is not
     moved.
  3. Tap the pad again to finish. The length rounds **up** to 1, 2 or 4 bars (3 bars → 4).
  4. If he never taps, the pad closes itself after 4 bars.
- **What's kept.** Exact start times, how long each note is held (a chord held a whole bar stays
  one held chord), and velocity.
- **Layers stack.** Any number of pads can play at once.
- **Latch and momentary.**
  - A pad starts sounding the instant it's pressed.
  - Let go quickly (under about 0.35 s) and it latches on.
  - Hold longer and it plays only while held, stopping on release.
  - A quick tap on a latched pad turns it off.
- **Instant, but locked to the bar.**
  - A pad switched on mid-bar plays from its own matching position, so it's always in time.
  - Chords that should already be sounding at that point start right away, at their recorded
    velocity, and end at their recorded ends.
- **Clear.** Hold a pad and tap ▶/■.

### Exact feel

- Live recording on Drums and Bass keeps each note's offset from the nearest step.
- Lights and step editing still work on the step grid.
- A hit slightly early for step N belongs to step N and plays slightly early.
- An app setting, "Snap recordings to 1/16", restores the old behaviour. It is off by default.

## My calls (Guy can override)

### Key change

- **Hold the left knob and turn:** change the root.
- **Hold a track key, hold the left knob, and turn:** change the scale. Hold-track-key plus right
  knob stays loop length.
- The screen shows the key for about 1.5 s while turning, and the sequencer screen shows it all
  the time.
- **Recorded parts follow the root (Guy chose this).**
  - Changing the root moves recorded Bass notes and Synth pads by semitones, live, even while
    playing.
  - Changing the scale affects only notes played afterwards. Recorded notes are never re-voiced.
  - Drums never move.
- **How (my call): each note is stored relative to the root it was recorded in.**
  - Stored value = pitch − fold(root at record time).
  - Played pitch = stored + fold(current root).
  - fold(r) = ((r + 6) mod 12) − 6, so each root maps to −6…+5 semitones from C.
  - Result: each root step moves the music one semitone the way the knob turned, and it always
    stays within half an octave of where it was recorded. Going round the circle makes one octave
    jump, at the F♯↔G boundary.
  - Values are clamped to 0–127.
- Old saved Bass notes have no recorded root. They load as if recorded in the root that is
  current at load time, so nothing moves on load.

### Downbeat hiccup

- Today a screen redraw is allowed to start exactly at each bar line (`seq_on_step`,
  `pos % 16 == 0`), so it competes with the downbeat notes.
- **Fix:** allow the bar-line redraw only after step 0's notes have been sent, and no sooner than
  one tick later.
- **Check during build:** measure the worst single render step on the device. If any step costs
  more than about 2 ms, split it further, because notes between steps now matter.

### Loop length for Drums and Bass

- While a track key is held, the screen shows a hint: "turn ▸ length 1·2·4 bars / tap ▶ clear".
- The bar counter ("bar 2/4") is always shown.
- Synth has no track length any more (each pad has its own). Holding Synth shows "pads set their
  own length".

### Storage

- **Shared pad note pool:** 384 notes × 6 bytes.
  - Each note: start (16-bit, in sub-steps within the pad), length (16-bit sub-steps), pitch,
    velocity.
  - Sub-step resolution: 96 per 16th, about 1.3 ms at 120 BPM.
- **Pad table:** 16 entries of {state, bars, first-note index, note count}. A pad's notes are kept
  contiguous and sorted by start; clearing a pad compacts the pool.
- **Drums:** one signed offset byte per (step, sound).
- **Bass:** one signed offset byte per note slot.
- Synth's old step-grid storage is removed, which pays back about 0.8 KB.
- Net new RAM is about 2.5–3 KB. Check `mem_free` on the device before and after.
- **Pool full:**
  - Recording stops adding notes and the pad closes early.
  - The screen says "pad memory full", and the pad keeps what it has.
  - The app's status line shows pool use on sync.

### Playback scheduling

- Events are scheduled per clock tick with a sub-tick time computed from the measured tick
  interval: Logic's recent tick spacing, or the internal tempo.
- Early events (negative offsets) are issued during the previous step's ticks.
- Synth's sounding table grows from 16 to 24 notes for stacked pads. If it's full, the oldest
  pad note is stolen and gets a note-off, so nothing sticks.

### Starting from stopped

- If the sequencer isn't playing when the first note goes into an armed pad, the internal clock
  starts at that note, which becomes beat 1. There is no count-in.
- If Logic later starts, the sequencer follows Logic as now.

### Smaller calls

- **Undo (left click)** on Synth removes the most recent pad recording.
- **Old patterns:** saved Synth steps are converted into pad 1 (snapped timing, the track's old
  length), so nothing is lost.
- **Pad lights:**
  - empty: dim grey
  - armed: blinking Synth colour
  - recording: fast blink
  - recorded and off: dim Synth colour
  - playing: bright Synth colour, with a white flash on each pass start
- **Saving:** pads are saved with the pattern (on stop, when writable), as now.

### Pad edge cases (settled in the builder read-through)

- **One pad records at a time.** Tapping another empty pad while one is recording finishes the
  current pad (rounded up as usual) and arms the new one.
- **No double notes.** While a pad records, the notes he plays are heard live and aren't replayed
  on top of themselves until the next pass, the same as the existing skip logic.
- **Holding an empty pad** arms it, the same as a tap.
- **Latched pads survive stop/start.** They stay latched, and they keep playing when he leaves
  sequencer mode (same ruling as the first version).
- **The snap toggle** is a device setting, saved with the pattern and synced to the app.

### Logic guide (app)

A section in the Logic setup guide covering:
- record-arming the Drums, Bass and Synth tracks;
- turning on Logic's "Auto demix by channel if multitrack recording" so each channel lands on its
  own track;
- pressing Record while the sequencer plays.

## Left to the builder

- Exact light colours and screen layout within the existing OLED style.
- How the scheduler finds the next events efficiently, as long as it's allocation-free and the
  loop stays tight.
- Message format for new app settings (snap toggle), following the existing `set_seq`.

## Open questions

None. Key-change behaviour was settled as option (b), root only.
