# Voyager Sequencer — Design

Date: 2026-12-09 · Status: draft for Guy's approval · Firmware base: v2.4.0 (CircuitPython 10.1.4, precompiled `voyager_fw.mpy`)

## Intent

Guy wants to build grooves on Voyager itself: a drum groove, a bassline and a synth part, **played in live** over a loop. Each part plays into its own Logic Pro instrument, locked to Logic's tempo. The layout should use as many of the 28 keys as possible **while staying intuitive**: he should be able to understand it by looking at the lights.

## Goals

- Three tracks — **Drums, Bass, Synth** — playing together as one loop.
- **Live recording** over a running loop, layering pass after pass (overdub).
- Loops of **1, 2 or 4 bars per track** (a 1-bar groove under a 4-bar bassline, all lining up every 4 bars).
- **Locked to Logic** (MIDI clock + Start/Stop) when Logic plays; own tempo when it doesn't.
- The grid always shows the pattern, with a moving light for the playhead.
- Easy fixes: tap a step to delete it, undo the last recording pass, clear a track.

## Non-goals (v1)

- Swing, humanise, unquantised recording (Logic can do these when it records the output).
- Editing a step's pitch, velocity or length after recording (delete and re-record instead).
- Loops longer than 4 bars, pattern chaining, song mode, multiple saved patterns/scenes.
- Editing patterns in the web app.

## Anti-goals (failure even if it "works")

- **Audible timing wobble.** A groove that drifts or flams is useless.
- Breaking or slowing existing modes, layers, Logic feedback, peek or zones.
- Losing a pattern by accident (one stray press must not erase work).
- Needing the browser open for the sequencer to run.

## Constraints

- Feather RP2040, CircuitPython 10.1.4. One main loop, with no threads or interrupts available to user code. The loop runs keys, knobs, serial, MIDI in, LEDs, OLED.
- Screen redraws are slow relative to musical timing. They already run in ~10 small steps and are held back while notes are playing (v2.3). **The sequencer is always "playing"**, so it needs its own redraw rule (see Screen).
- RAM: precompiled firmware; patterns must fit comfortably (target < 4 KB).
- MIDI clock from Logic: 24 ticks per quarter note → **6 ticks per 16th step**. Logic sends Start/Stop/Continue, and **Song Position Pointer (0xF2)** before Continue. The v2.4 parser currently ignores 0xF2 data and must learn it.
- The keyboard has no audio; all sound comes from Logic instruments.

## Approaches considered

- **A — Sequencer in the firmware (chosen).** Patterns and playback live on the keyboard; timing follows Logic's clock when present, an internal clock otherwise. Keys, lights and timing share one loop, so it feels immediate and works with nothing else open. Trade-off: CircuitPython timing jitter of ~1–2 ms (inaudible for grooves if the loop is kept light), and patterns are limited by board RAM.
- **B — Sequencer in the web app.** Easy UI and lots of memory, but the browser must stay open, and Chrome throttles timers in background tabs, so timing drifts exactly when Guy switches to Logic. Rejected.
- **C — Drive Logic's own Step Sequencer / Live Loops.** Mature engine, but Logic doesn't send the pattern back, so the grid can't show steps or the playhead. Rejected.

Guy picked **A**.

## The design (decided with Guy)

### Layout — "when" on the left, "what" on the right

```
 col: 1   2   3   4  │  5     │  6    7
 row1 [ 1  e  &  a ] │ DRUMS  │ s1   s2
 row2 [ 2  e  &  a ] │ BASS   │ s3   s4
 row3 [ 3  e  &  a ] │ SYNTH  │ s5   s6
 row4 [ 4  e  &  a ] │ ▶/■    │ s7   s8
      one bar, 16 steps  track   sounds / notes
```

- **Left 4×4 = one bar of 16 steps.** Each row is a beat, and across a row are its four 16ths.
- **Column 5:** track select (Drums / Bass / Synth) and **▶/■** at the bottom.
- **Right 2×4 (8 keys):**
  - Drums: 8 drum sounds.
  - Bass / Synth: the 8 notes of the current scale, one octave from root to root (degrees 1–7 plus the octave).

### Recording (live)

- **Arm:** hold ▶/■ ~0.5 s. The track key flashes red while armed and recording.
- Recording starts at the next bar line, so you get a bar to get ready.
- Play the right-hand keys while the loop runs. Every pass layers onto the last; **tap ▶/■** to stop recording and keep playing.
- Notes **snap to the nearest 16th**. Held notes keep their length in steps (minimum 1). Chords are allowed: several keys at once.
- What you play is always heard immediately as you play it, recording or not. You don't hear it twice on the pass where it was recorded.

### Editing

- **Drums:** pick a sound (right block; tapping it also plays it), then tap steps on the left to toggle that sound on/off at each step. The left grid shows the steps of the selected sound.
- **Bass / Synth:** the left grid lights every step where a note starts. **Tap a lit step to delete** the notes starting there.
- **Undo:** left knob click removes everything added in the last recording pass.
- **Clear a track:** hold its track key and tap ▶/■.

### Loop length and bars

- Each track is **1, 2 or 4 bars**: **hold the track key and turn the right knob**. The screen shows e.g. "BASS 4 bars".
- Recording runs across all bars of that track's length.
- **The grid follows playback** (it shows the bar that's playing).
- **Tap the current track key** to pin the grid on the next bar for editing (playback continues). Tapping past the last bar returns to following playback.
- The screen shows "bar 2/4".

### Knobs in sequencer mode

| Control | Action |
|---|---|
| Left turn | Octave of the note keys (Bass/Synth); ignored on Drums |
| Left click | Undo last recording pass |
| Right turn | Recording velocity |
| Hold track key + right turn | Track length 1 / 2 / 4 bars |
| Hold right + turn | Internal tempo (only when Logic isn't sending clock) |
| Right click | Next mode (as everywhere else: how you leave the sequencer) |
| Long press either | Macro overlay, as today |

### Timing

- **Logic playing (clock arriving):** steps advance every 6 clock ticks. Start resets to step 1; Stop stops and sends note-offs for anything sounding. Continue resumes from the Song Position Pointer.
- **No clock:** ▶/■ starts and stops the keyboard's own clock at the internal tempo (default 120 BPM). If Logic starts sending clock, Logic takes over.
- Note-offs are scheduled by step count, so a 3-step bass note ends exactly 3 steps later.

### Output

- Each track sends on its own MIDI channel so each goes to its own Logic instrument (put each Logic track on that channel's input). **Drums ch 10, Bass ch 2, Synth ch 3** (defaults, changeable in the app).
- Default drum sounds (General MIDI): Kick 36, Snare 38, Closed hat 42, Open hat 46, Clap 39, Low tom 45, Rim 37, Crash 49.
- Bass and Synth use the keyboard's current key and scale (the same root/scale as Manual and Smart). Bass starts at octave 2, Synth at octave 4.

## The builder's calls (Claude's proposals, open to correction)

- **Where it lives:** a fourth built-in mode, **SEQ**, after Drum in the mode cycle. The web app shows a read-only view of it, plus a small settings panel: channels, drum notes, internal tempo.
- **LEDs:**
  - Each track has a colour (drums orange, bass blue, synth purple).
  - Steps with notes are lit in that colour; empty steps are dark, with a faint glow on the first step of each beat so the beats are visible.
  - The playhead step is white.
  - The selected track key is bright and the others dim. ▶/■ is green while playing and red while recording.
  - Right-block keys show the track colour, and the selected drum sound is brighter.
- **Screen:** an SEQ header with the track name, then "bar x/len", tempo with ▶/‖, a REC marker, and the selected sound or octave and velocity. While playing it redraws **only on bar changes and state changes**, never mid-bar, one small step per loop pass.
- **Undo depth:** one pass.
- **Polyphony:** up to 4 notes starting per step per melodic track.
- **Pattern storage:** in RAM. Saved automatically to `/seq/pattern.json` when playback stops, if the keyboard is in save mode. Reloaded at power-up.
- **Out-of-range notes** (octave shifted too far) are skipped, as everywhere else.
- **Drum velocity:** each drum hit stores its own velocity: from how it was recorded, or the current recording velocity when a step is tapped on.
- **Shortening a track** (4 → 2 bars) hides bars 3–4 rather than deleting them; lengthening again brings them back.
- **Arming when stopped:**
  - Internal clock: holding ▶/■ arms recording and starts playback. The first bar is a count-in (beat rows flash on the left grid, and the screen counts 4-3-2-1), then recording starts.
  - Logic sending clock but stopped: arming waits for Logic's Start, and recording begins with Logic.
- **Playhead when the grid is pinned to another bar:** not shown on the grid (it's in a different bar). The screen still shows which bar is playing.
- **Note keys outside recording** always play live on the track's channel, so you can audition or jam without recording.
- **Data layout:** fixed-size bytearrays per track (64 steps × up to 4 notes: pitch, velocity, length), so memory stays flat and nothing is allocated while playing.

## Decided after review

- **The loop keeps playing when you switch to another mode** (Guy approved, 2026-12-09), so he can jam in Manual or Smart over his own groove. Other modes' screens show a small play marker while it runs, and ▶/■ in SEQ is the only way to stop it besides Logic's Stop.

Status: **approved** 2026-12-09.

## Left to the builder

Internal scheduler details, the parser change for Song Position Pointer, exact screen layout within the rules above, app panel layout, and test coverage (the existing desktop test harness plus new sequencer tests: timing at 120/174 BPM, overdub, length changes mid-play, SPP resume, stop note-offs).
