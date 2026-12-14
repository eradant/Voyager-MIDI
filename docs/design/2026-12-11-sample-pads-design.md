# Voyager sequencer, round 3: Synth sample pads and recorded pad sessions

Date: 2026-12-11 · Status: draft for Guy's approval · Replaces the "Synth pads" part of `2026-12-11-sequencer-pads-design.md` (round 2). Everything else from round 2 stays: exact feel, key change, the downbeat fix, the Logic guide.

## Intent

Guy wants the Synth pads to behave like a sampler, not a looper.
- **Pads are instruments.** He records a phrase into a pad, and from then on hitting the pad plays that phrase **instantly**, from its start.
- **Performing:** in play mode Drums and Bass run their sequences, and he plays the pads live over them.
- **Capturing a performance:** holding ▶/■ starts a recording session that records his pad hits over the Drums/Bass loop, so the performance becomes part of the pattern.

Round 2's bar-locked looping pads (they joined mid-loop and rounded to bars) don't fit this. He tried them, and they work technically, but not the way he plays.

## Goals

1. **Hitting a recorded pad plays its phrase instantly from the top.** One press does all three things, depending on how long it's held:
   - **Tap** (let go within 0.35 s): the whole phrase plays once.
   - **Hold, then let go:** it plays while held and cuts off on release.
   - **Keep holding past the end:** it starts again and loops until release.
2. **A quick double tap latches the pad into a loop, for drones.**
   - The second tap (within 0.3 s of the first press) does **not** restart the phrase; it turns what's playing into a loop.
   - A single tap on a latched pad stops it.
3. **Filling a pad:**
   - Tap an empty pad and it blinks. Recording starts with the first note.
   - Tap the pad again to finish. The phrase ends **exactly** at that tap, with no bar rounding. It auto-closes after 4 bars.
4. **Recording a session:**
   - With Synth selected, hold ▶/■. Recording starts at the next bar, as Drums/Bass do today.
   - Every pad hit is captured with its exact press time and what happened after: a tap, a release at a given time, or a latch.
   - The Synth session has its own 1/2/4-bar length. Each pass adds to it, and left click undoes the last pass.
   - On playback the engine "presses" the pads at those moments, exactly as played.
5. **Live play on top of a playing session always works.**

## Non-goals

- Bar-locked pads, or joining a pad mid-phrase (round 2 behaviour, removed).
- Editing individual hits in a session on the keyboard: record, overdub, undo, clear only.
- Pitch-shifting a pad from the keys (for example, one pad played chromatically). Root transpose still applies.
- Sample audio. "Samples" are MIDI phrases, sent to Logic on the Synth channel.

## Anti-goals

- Any delay between hitting a pad and hearing it.
- A note left stuck on when a voice is cut, restarted, unlatched, stolen, or when the transport stops or jumps.
- Gestures that fire by accident. This is why "clear" moves off "hold pad + ▶/■", which collides with gate-holding a pad while stopping the transport.
- Undoing round 2's CPU work. The scheduler stays event-to-event, and nothing allocates in the playback path.

## Approaches considered

1. **Record the pad hits (chosen).**
   - Pads are voices. A session stores only hits (pad, press time, end).
   - Small, about 0.6 KB. Re-recording a pad changes what its hits play.
   - Reuses the exact-feel scheduler, stuck-note protection and undo.
2. **Record the notes the pads produce, into a Synth note grid.**
   - Rejected: much more memory, Bass's 4-notes-per-step limit breaks stacked chords, and editing a pad wouldn't change the session.

## Decided with Guy

- Tap = once, hold = gate, continued hold = loop, double tap = latch (drone), single tap on a latched pad = stop.
- A pad phrase ends exactly where the finishing tap lands.
- Hold ▶/■ starts a session recording of pad hits over Drums/Bass. Live play works over playback.
- Clearing moves to: **hold the Synth track key + tap a pad** clears that pad. **Hold the Synth key + tap ▶/■** clears the session.
- Approach 1.

## My calls (Guy can override)

### Starting and stopping

- **Pads need the clock.** Phrases follow tempo, stored in sub-steps like round 2. If the sequencer is stopped, hitting a recorded pad, or the first note into an armed pad, starts the sequencer the way ▶/■ does: it joins Logic if Logic is playing, otherwise it starts the internal tempo.
- **Stop and transport jumps** (Logic Start, relocate) end every sounding pad, drones included. Session hits then play from wherever the loop is.

### Pad behaviour

- **Re-hitting a pad that's already sounding** restarts it from the top, after note-offs for its current notes. Different pads play together freely.
- **A drone left latched when a session pass ends** is recorded as covering the rest of the loop. On replay it keeps sounding through the loop wrap rather than re-triggering at its press point.

### Session data

- **Hits:** a fixed pool of 128, each with:
  - pad (1 byte);
  - press time within the session loop (u16, in sub-steps);
  - end (u16): the release time, `TAP` = play the phrase once, or `LATCH` = until stopped/the loop ends.
- **Pass and undo:** a pass is one loop of the session's length, as for Drums/Bass. Undo removes the hits added in the last pass.
- **When the pool is full,** new hits aren't recorded (they still play live) and the screen shows "hits full".
- **Clearing a pad keeps its hits** in the session. They play silence until the pad is recorded again, so you can swap a sample under a recorded performance.

### Saved patterns

- Pattern files become `"v": 3`.
- Each pad is saved as `[length_sub, notes]`, and the session as `"hits": [[pad, on, end], …]`.
- **v2 pads load** with `length = bars × bar` and their notes unchanged; their old on/off state is dropped.
- **v1 Synth steps** still become pad 1.

### Lights (Synth selected)

| Pad state | Light |
|---|---|
| empty | dim grey |
| armed | blinking Synth colour |
| recording into it | solid red |
| recorded, silent | dim Synth colour |
| sounding (one-shot / gate / loop) | full Synth colour |
| latched drone | full colour with a slow white pulse |

Lights update on press, release and when a voice ends, never on a fast timer; only the armed blink and the drone pulse use the 0.125 s timer.

### Screen

- Holding the Synth key shows "turn>len 1 2 4 · tap pad>clr · tap▶>clr hits".
- The Synth page shows the pad memory and the session hit count.

### Settled in the builder read-through

- **Double-tap window:** the second press must come within 0.3 s **after the first tap is released**, measured from release, since a tap itself takes about 0.1–0.2 s.
- **Not hits:** arming or finishing a pad (tapping an empty, armed or recording pad) is never recorded as a session hit. Neither are the Synth note keys themselves, which play live notes and fill an armed pad.
- **Same pad, two sources:** if a session hit and a live hit land on the same pad, the newest press wins and the pad restarts.

## Constraints (unchanged from round 2)

- RP2040 CircuitPython, `.mpy`.
- Fixed buffers allocated at startup; nothing allocates while playing; integer musical time.
- The scheduler jumps from event to event: pad voices each expose their next event time, like round 2's `pad_next`, and session hits are found the same way as grid entries.
- Re-check free RAM on the device after install (12 KB floor, otherwise shrink the pools).

## Left to the builder

- Internal names and how voices find their next note efficiently.
- The exact light colours for the pulse.
- The 0.3 s double-tap window and the 0.35 s tap/hold threshold are named constants and can be tuned later.

## Open questions

None.
