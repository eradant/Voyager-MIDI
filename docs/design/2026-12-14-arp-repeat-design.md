# Arpeggiator, chord latch and note repeat

Date: 2026-12-14 · Status: draft for Guy's approval

## Intent

Guy wants two performance helpers that keep time for him:
- **Arpeggiator:** hold a chord in Smart (or Manual) mode and it ripples. It also plays over a running loop in sequencer mode.
- **Note repeat:** hold a drum pad and it retriggers in time, for rolls.

Both follow Logic's tempo when Logic plays, and the keyboard's own tempo otherwise.

What he plays with them should also be **recordable**: into a pad, into a sequencer track, or by Logic. Settings are set once in the app; the keyboard only needs on/off.

## Goals

1. **Arpeggiator** in Smart and Manual mode, and on the Bass/Synth note keys in sequencer mode.
   - **Patterns:** up, down, up-down, random, as played.
   - **Rate:** 1/4, 1/8, 1/8T, 1/16, 1/16T, 1/32.
   - **Octave range:** 1–3.
   - **Note length:** half a step.
   - **Latch** (optional): the arpeggio keeps going after you let go, until the next chord.
2. **Note repeat** in Drum mode and on the sequencer's Drums track, with its own rate (same choices).
3. **Tempo and phase:**
   - **Sequencer playing:** locked to the loop.
   - **Logic playing:** locked to Logic's beat.
   - **Neither:** the keyboard's own tempo.
4. **Recording:** arpeggiated and repeated notes are recorded exactly like fast finger taps. That covers a pad being filled, a track recording with exact feel, and Logic recording the MIDI.

## Non-goals

- Changing arp settings from the keyboard (settings live in the app).
- Swing, accent patterns, or step-programmed arps.
- Arpeggiating custom layers.
- Changing what Logic's own Arpeggiator plug-in does.

## Anti-goals

- Any stuck note: from releasing keys, latch, mode switches, Stop, settings changes, or notes out of range.
- A first note that waits for the grid: pressing a chord should sound at once.
- Timing wobble in the sequencer's existing parts.
- Running out of memory and going dark. The new module must be small, and free RAM is checked after install.

## Constraints

- RP2040 CircuitPython `.mpy`; RAM is tight (check "KB free" before and after).
- Integer time only; no allocation in the per-pass timing path.
- Reuse what's there:
  - the sequencer engine's position and `press` / `release` (with exact feel);
  - Logic's clock tick counter in the firmware;
  - the existing note-on/off helpers in Smart/Manual/Drum mode.

## Approaches considered

1. **"Fast finger" module (chosen).** A new module `perform` watches the held notes and presses/releases them in time through the same paths as real keys. Recording works for free, and the engine is untouched. The cost is a few KB.
2. **Inside the sequencer engine.** Rejected: it would need a "silent running" clock for Smart mode, plus special recording paths.
3. **Logic's own Arpeggiator/Note Repeater.** Rejected: Logic-only, with no on/off on the keyboard, and pads would record plain chords.

## Decided with Guy

### Keyboard switches (left-knob click toggles the "performance helper")
- **Smart/Manual:** click toggles the arpeggiator; the screen shows `ARP`.
- **Drum mode:** click toggles note repeat; the screen shows `RPT`.
- **Sequencer:** hold a track key and click. Bass/Synth toggles the arp for that track; Drums toggles note repeat. A plain click is still undo.

### App settings
- **Where:** a new "Arp & Repeat" section in Settings.
- **Defaults:** up, 1/16, 1 octave, latch off, note length half a step, repeat 1/16.

## My calls (Guy can override)

### Timing
- **Rates in sub-steps (96 per 16th):**

  | Rate | Sub-steps |
  |---|---|
  | 1/4 | 384 |
  | 1/8 | 192 |
  | 1/8T | 128 |
  | 1/16 | 96 |
  | 1/16T | 64 |
  | 1/32 | 48 |

- Steps fall on multiples of the rate from bar 1, so they're locked to the bar.
- **First note immediately:** a new chord (or the first held pad) sounds on press. Following notes snap to the next grid point, then every rate after that.
- **Clock source, in priority order:**
  1. The sequencer engine's position, when it's playing.
  2. Logic's clock tick count since Start (24 per beat = 16 sub-steps per tick), interpolated between ticks, when Logic is playing.
  3. A free-running timer at the sequencer's tempo.

### Arp notes
- The held set is the notes your keys would have played, in press order. Smart chords count as all their notes, including modifiers.
- Octave copies are added at +12 and +24; notes above 127 are skipped.
- **Up-down** doesn't repeat the top and bottom notes. **Random** never repeats the previous note when it has a choice.
- **Velocity:**
  - Smart/Manual: the knob velocity as it is now.
  - Sequencer: the recording velocity.
- **Latch:**
  - When every key is up, the arp keeps cycling the last set.
  - The next key press after that starts a new set.
  - Pressing more keys while some are held adds to the set.
  - Turning the arp off, switching mode, or Stop ends it.

### Note repeat
- **The first hit sounds at once,** then retriggers on the repeat grid while held.
- **Several held pads** each retrigger.

### In sequencer mode
- Each arp or repeat note is a press/release into the engine on a private key number, so it records like a finger tap. Pads fill with arpeggios, and track recordings get exact feel.
- With the arp on, the real note keys only change the held set; they don't sound directly.

### Teaching overlay and screen
- The teaching overlay still shows the held chord.
- `ARP` / `RPT` show in the mode header area when on.

### Settings persistence
- Settings are stored in the existing saved pattern file under `"perform"`, alongside the sequencer settings.
- They're sent with `set_perform`, and reported back in the keyboard's status message.

### Settled in the builder read-through

- **Separate switches:** Smart and Manual share one arp switch. In the sequencer, Bass and Synth each have their own arp switch, and Drums has its own repeat switch. The sequencer switches don't affect Smart/Manual, and vice versa.
- **Clock changes:** if the clock source changes mid-arpeggio (Logic starts or stops, or the sequencer starts), the next step simply lands on the new source's grid. No notes are dropped or doubled, and the sounding note ends normally.
- **Settings changes:** a new rate, pattern or octave range takes effect from the next step.

## Left to the builder

- Module structure and names.
- How the clock source is chosen each pass.
- The app section's layout, in the existing settings style.
