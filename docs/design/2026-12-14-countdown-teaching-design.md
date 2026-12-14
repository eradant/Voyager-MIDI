# Count-in countdown + Smart-mode teaching overlay (short design)

Date: 2026-12-14 · Status: approved by Guy ("go for it")

## Intent
- **Countdown:** the count-in bar should read 4, 3, 2, 1 as it goes, not a frozen "COUNT 4".
- **Teaching overlay:** in Smart mode, holding a chord shows which single-note keys make it up, so Guy learns the harmony while playing.

## Design
- **Countdown:**
  - During the count-in, the sequencer screen shows the beats left as a large number in the state area.
  - Each count-in beat is allowed to redraw the screen.
  - **Why it was stuck:** while playing, redraws are held back to bar lines to protect timing, and the whole count-in sits inside one bar.
- **Teaching overlay (Smart mode only):**
  - **What lights:** while a chord key on row 3 is held, the single-note keys on the top two rows (row 2 = base octave, row 1 = octave up) that play the chord's notes light white.
  - **Matching:** exact pitch first. A chord note with no exact key, such as the Sub modifier's low root, lights the row-2 key with the same note name.
  - **Modifiers:** changes from modifiers (+7th, +9th, sus, inversions, Sub) are included, because the overlay uses the notes actually sounding.
  - **Several chords held:** the union of their keys lights.
  - **Releasing:** when a chord is released its keys return to normal, unless another held chord still uses them.
  - **Overlapping a played key:** a highlighted key you press yourself shows its normal pressed look while held, then goes back to white.
  - **Mode changes:** switching mode clears the overlay.
  - **Always on, no setting:** it only appears while a chord is held.

## Approaches
- The idle-colour function returns the overlay white for highlighted keys, so every existing light-refresh path (release, feedback, tours) respects it. (Chosen.)
- A separate overlay pass after each refresh: rejected, because it needs more code paths and risks flicker.

## Non-goals
- Showing chord tones in Manual mode or for custom layers.
- Showing them on the OLED.
