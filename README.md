# CalmComposer v2

A free MIDI idea generator for calm piano, piano + nature and relaxing lofi.

## How to use
1. Pick a **Style** (Calm Piano, Piano + Nature, Relaxing Lofi, Sleep Ambient) or a **Mood**
   (Happy, Sad, Hopeful, Dreamy, Peaceful, Melancholic, Mysterious, Romantic, Nostalgic,
   Uplifting, Rainy Day), then press **GO**. Press it again for a new idea.
2. **Play / Stop** to listen (Windows built-in synth). **Export** saves a .mid for your DAW.
3. Six tracks, each with its own mode (Melody, Arp, Chord, Rhythm, Pad, Bass, Drums),
   instrument, octave and volume. **M** = mute, **S** = solo, **New** = new idea for that track only.
4. **Chords:** click a chord in the bottom lane and pick any chord from the list
   (the 7 chords of the key, or "Any chord" for every note and type), or "Type a chord...".
   Or type a whole progression in the **Chord progression** box (e.g. `C Am F G` or
   `Dm7 G7 Cmaj7`, one chord per bar) and press **Apply chords**. All tracks re-fit.
   Chords follow the **Key**: change Key to D and `C Am F G` becomes `D Bm G A`.
   Key + Scale together make the key: A minor = Key A + Scale Minor.
5. Click inside a track lane to add a note; click a note to remove it.
6. **Gen Chords** = new progression. **Gen Variation** = new melody/arp/rhythm over the same chords.
7. Sections **A-F** hold different ideas. Tick **Song mode** to play A to F in order,
   and use **Export song** to save them all as one MIDI file.
8. Same seed + same settings = same music. Tick **Lock** to keep a seed.

Population = how many notes are played. Complexity = how adventurous the notes are.

## Release mode (Spotify singles / YouTube long videos)
1. Pick a **Platform** preset (Sleep Music, Study Lofi, Meditation, Spa & Relax, Rainy Cafe,
   Healing Piano, Morning Calm, Focus Ambient). It sets the sound, tempo and a suggested
   **Length** (about 3 min for singles, 30-60 min for long videos). You can change the length.
2. Shape the idea you like in the normal editor (chords, key, tracks, instruments).
3. Press **Build full track**. Your current chords become the Theme. The app adds a soft Intro,
   Theme and Contrast parts with new melodies, slow density waves so it never feels static,
   and an Outro that fades out and ends on the home chord. The coloured bar shows the structure.
4. **Play / Stop full** to listen, **Export full track** to save one MIDI file of the whole piece.
   Repeats never loop identically: Contrast parts rotate through other progressions, repeats get
   new chord colours (add9, maj7...), smooth new voicings and new bass / chord rhythms.
   Rebuild after you change chords, a track's mode or octave. Volume, mute, solo and instruments
   apply at export time.

## Run with Python
    python app.py
No packages needed (Tkinter ships with Python).

## Build the .exe on GitHub
Upload `app.py`, `engine.py` and `.github/workflows/build.yml`, then open
Actions > Build Windows EXE > Run workflow. Download `CalmComposer-windows`
from the run's Artifacts.

## Tip
Windows' built-in piano is basic. Drag the exported .mid into your DAW and use a
nicer piano / Rhodes, then layer your own rain, birds and water recordings.


## New in v4

- **Real ending**: the last section of a full track now finishes V -> I and every track holds the final chord for one full bar at normal volume (no more fading to silence).
- **Velocity editor** (under the piano roll): shows the selected track. Click a track's number or its lane to select it. Drag the dots up/down, press **Randomize** (Deviation = how far each note can move, default 18) or **Ramp** (from -> to across the section, default 100 -> 127).
  Note: "Build full track" regenerates notes, so edit velocities after building / on the section you export.
- **Import MIDI chords**: pick a chord-progression .mid file. One chord per bar is detected, the Key and Scale are set from the file, and the tracks are regenerated on those chords. Works best with simple block-chord MIDI.
- **Piano keys** beside every lane with octave labels. Octave numbers now follow Ableton (C3 = middle C, MIDI note 60), so the Octave spinbox is one lower than before.
- **Track 7: Strings** (muted by default - untick M to use it). Mode "Strings" plays long chord pads.

## v4.1

- **Big piano roll** of the selected track (under the overview). Click a track number / lane to choose it. Click to add or remove notes. Maximize the window to make it taller.
- **MIDI Library...** (next to Import MIDI chords): choose your Unison folder once (it is remembered). Search e.g. "Db Lydian Prog 03". *Use as chords* for Chord Progressions (Key and Scale are read from the folder name, e.g. "02 - Db Ionian"); *Load notes into selected track* for Melodies / Mono / Poly. Individual Chords are added to the progression box. If you never open the library, generation works as before.

## v5 (Suno-style interface)

- Black and blue theme. Top transport bar: rewind, stop, play, loop, position clock, BPM / time signature / key chips, Undo / Redo, Export menu, Library.
- **Timeline of clips** for the full track (after "Build full track"): bar ruler, time ruler, zoom (+ / -) and scrollbar. Click anywhere on it to play the full track from that point.
- **Undo / Redo** (last 40 changes) for notes, chords, velocity and generation.
- **Pan** on every track (double-click the Pan slider to centre) and a **Main** volume at the bottom left. They are sent as MIDI CC10 / CC7 live and in exported files.

## v5.1

- Library list uses the dark theme. (Audio WAV export was tried and removed: export MIDI and use your DAW's instruments.)

## v5.2

- New Style preset **Slow Ballad Hands** (Style list). Track 1 uses the new **Ballad** mode: a low root note in the left hand, a gently rolled chord on top, long pedal-style notes, with a soft second touch and a quiet high note now and then.

## v5.3

- **Chord Tree...** button (next to MIDI Library): a pop-up with the chords of your key as a tree (home chord in the centre), a short plain-English note for each chord, a piano that shows its notes, and a progression strip. Click a chord to hear it and add it; click a chord in the strip to remove it; **Apply to song** sets the chords. While the song plays, the current chord lights up.

## v6 (Flow piano)

- New track mode **Flow**: flowing solo piano (rolling broken chords over long low notes, pedal-length overlapping notes, wide range).
- Style list now has **Flowing Piano (average)** and **Flow 01 ... Flow 10**: each one copies the feel (note density, note lengths, low/mid/high layers, register, movement) measured from one of your reference piano files. Piano only - the other tracks are muted.
- **Learn from MIDI...** button: pick any piano MIDI file, the app measures its feel, sets Track 1 to Flow with that profile and the file's Key/Scale, and generates. GO / Gen Variation give new variations with the same feel.

## v6.1

- **Flow rewritten** after listening-style analysis of the reference files: a soft held chord (low root + chord tones) underneath, with an evenly spaced arpeggio of chord tones on top (repeating figures, rising runs and sparse bars), long pedal-style held notes, and rests. No more random notes.

## v6.2
- One **Preset** menu (Piano styles / Reference styles / Moods / Release targets) replaces Style + Mood + Platform.
- Changing anything during playback now continues from the start of the current bar (no restart from the beginning); Windows timer set to 1 ms for steadier timing.
- Controls grouped into Song / Feel / Chords; status text moved to a bar at the bottom.
- New logo and app icon (`calmcomposer.ico` must sit next to app.py; build.yml embeds it).

## v6.3
- Compact bottom panel: the big piano roll and the velocity editor are always visible again.
- Release row merged into the top bar; the full-track Timeline opens with the Timeline button (and automatically after Build full track).
- Velocity by role (soft, relaxing): Pad 25-48, Strings 25-50, Chord/Arp 36-58, Bass 40-60, Ballad 40-68, Melody 46-72. Presets shift it: Sleep -8, Peaceful -6, Sad/Dreamy -4, Happy +6, Uplifting +8.
- Outro fades to 80% (not 65%) so the ending stays audible.

## v6.4
- **Density arc** for full tracks: sparse intro, fuller toward ~65 %, thinner ending (held chords always stay; at low density only beats 1 and 3 remain).
- **Phrase breathing**: short notes in the last beats of every 4th bar (more every 8th) are dropped, so melodies breathe. Also applies to GO.
- **Layers** switch: Preset (as the preset says), Full (everything but drums), Minimal (piano / melody + pad + bass only). Press Build full track again after changing it.

## v6.5
- **Notes: Normal / Clean** (top bar). Clean keeps only real chord notes (no passing or colour tones such as accidental 9ths/6ths). Switching keeps the same seeds, so you can A/B compare directly.

## v6.6
- **Structure: Story** (default) builds the full track from sections with jobs: Intro, Main A, Development, Main B, Emotional peak, Breakdown, Main C, Main A reprise, Outro. Plans for 3 / 5 / 7 / 10 minutes; every section is a multiple of 4 bars (Outro at least 8) so chord phrases always line up; lengths land within about 10 seconds of the target. Layers are added and removed per section (strings in Development/Peak, only piano + pad in the Breakdown, original melody returns in the Reprise). Over 12 minutes it falls back to Auto. **Auto** keeps the old method.
- Added a 7 min length; top bar split into two rows.

## v6.7 (Story polish)
- Emotional peak lift: melody doubled an octave up, pad with an upper octave, strings play if on.
- Smooth transitions: instruments that rest in the next part fade over the last 2 bars, ones that return enter softly over 2 bars, and the last bar before a change thins out.
- Pad shape: soft intro, swell at the peak, fade in the outro.

## v6.8
- New track mode **Tune**: a song-like melody. A 2-bar motif is answered and varied in 4-bar phrases (question, answer, rise, breath on a long chord tone) and ends on the chord. It follows the chords, sits in a singing register, and keeps the same motif across the whole song.
- All Flow presets now use Tune on track 4 (previously a muted Chord track). In Story builds, Main A, Development, Peak and Reprise share the tune; Main B / Main C bring a new motif; the Peak plays it an octave higher too.
- **Variety** (top bar: Off / Low / Medium / High, default Medium): on each GO the tempo moves a little around the preset's tempo (Low +-3, Medium +-6, High +-8 BPM), Medium picks a different friendly key, High any key, and Medium/High use the full chord-progression pool (now 16 major, 14 minor patterns). Tick Lock (seed) or set Off to keep everything fixed.

## v6.8.1
- The old **Variation** button is now **New ideas**: it presses New on every melody-type track at once (Tune, Flow, Melody, Ballad, Arp, Rhythm). Chords, Bass, Pad and Drums stay. Each track still has its own New button for one track only.

## v7.0
- **Chord Tree** follows the Chords setting: with 7th chords it shows Dmaj7, F#m7, A7 ... and the numerals (Imaj7, iii7, V7). Chord names use sharps in sharp keys (C#m, not Dbm).
- **Sustain pedal** (CC64): piano-type tracks get pedal-down on every chord change (lifted just before the new chord, pressed just after) and at least every 2 bars. In MIDI export and live preview. Export menu > "Sustain pedal for piano tracks".
- **Expression swells** (CC11) for Pad / Strings in full tracks: soft intro, swell at the peak, fade in the outro (follows the Story parts). Export menu toggle.
- **Section markers**: every part of a full track (Intro, Main A, ...) is written as a marker, so it shows up as a locator in Ableton.
- **Export > Each track as its own MIDI file (stems)**: one .mid per audible track, with tempo and markers.
- **Project > Save / Open project** (.calmproject): all settings, tracks, sections and the built full track.

## v8.0
- **Learn from MIDI v2**: now learns bar-by-bar rhythm and contour (not your notes). New **Style** slider (0 = old patterns, 1 = follow the reference closely). Flow 01-10 presets include their learned patterns (file `styles_data.py`).
- **Rich 9ths** option in Chords (maj9, m9, add9, 6 ...).
- **Project menu**: Quality check, Favourites (save/reload good seeds), Save/Load learned style (.calmstyle).
- Upload 4 files to GitHub: app.py, engine.py, chordtree.py, styles_data.py.

## v8.1
- Gen Chords: every 4-bar block gets a different related progression (8 and 16 bars no longer loop one pattern).

## v8.2
- **Tune style** dropdown (bottom row): Motif, Call & Response, Slow stepwise, Sparse, Arc, Sequence, Lullaby, Echo, Pulse, Wave, Falling. Applies to tracks set to Tune (the 4th track in the Flow presets).

## v8.3
- Each track type has its own style button: **Arp style** (Up, Down, Up-Down, Thumb Up, Alberti, Rolling, Converge, Diverge, Waltz, Heartbeat), **Flow style** (Learned + Run Up/Down, Wave, Rolling, Alberti, Thumb Up, Passage, Gentle Rise, Sparse Drops, Cascade), **Tune style**.
- **Riff A-Z**: 26 named calm riffs (Lullaby, Raindrop, Sunrise, Velvet Jazz, Waltz Moon ...) for the Tune track. Same letter = same riff, following your chords and key.
- **My motif**: type your own notes (E5 F#5 A5 E5), choose the bars, read the Tips button. Warns about notes outside the key.
- v8.3b: style buttons and My motif moved to a Patterns panel in the empty left area under the tracks.

## v8.4
- **Slash chords** (E/G#, A/C#): type them, pick "Bass note (slash chord)" in the chord menu, and Import MIDI chords now keeps the bass note. Bass, Chord, Ballad and Flow tracks play the slash note.
- **My motif**: works on Tune AND Melody tracks, accepts dashes (E5 - F#5 - A5 - E5), `r` = rest, Apply button, and a Motif list of 16 ready-made motifs in your key.

## v8.5
- **Motion** row (Patterns panel): 9 feels (Adagio, Espressivo, Moderato, Vivace, Dynamic, Jazz Soft, Jazz Swing, Emotive, Avant Garde) x 10 numbered motions = 90 original patterns. Applies to Flow, Arp and Tune tracks at once; set Motion to Off to go back to the other style buttons. On a Tune track, Riff A-Z has priority over Motion.
- v8.5b: Espressivo/Emotive/Dynamic now differ per number (all 10 numbers distinct); same-note overlaps are trimmed so each note shows once.
- v8.5c: the last pattern button you touch wins (picking Arp/Flow/Tune style turns Motion off; Tune style/Motion turns Riff off), with a status message.

## v8.6
- **Motion track**: a new track type "Motion". Only tracks set to Motion play the Motion feel/number (Patterns > Motion trk). Arp, Flow and Tune are no longer changed by Motion.
- Every style list starts with **Off (generator)**; Motif list has **Off** (clears My motif).
- **Bass style** for Bass tracks: Heartbeat (root beat 1, octave beat 3), Root hold, Root + Fifth, Pulse, Gentle walk, Lofi bounce, Lullaby, Ambient drone, Approach note. Slash chords are respected.

## v8.7
- **Custom plan** box (new row under Length): type your own layout, e.g. `Intro 8, A 16, B 16, A 8, Outro 4`, then Build full track. Parts: Intro, A, B, C, Dev, Peak, Break, Reprise, Release, Outro (4 to 64 bars each). A second A comes back lighter. Empty box = normal Story plan. The "?" button shows tips.
- Story shaping still applies per part (soft intro, lift in B, lighter last A, fade-out). With Auto chords OFF, B and C use your own section B / C chords (buttons B, C) if you made them.
- **Auto chords** tick box + flavour (Family, Circle of fifths, 7th, 9th). ON = the app writes chords for every part; **Mixed flavours** gives each part its own; **Apply to Build full track** also uses Auto chords when the plan box is empty. All OFF by default (same behaviour as v8.6). Saved in the project file.


## v9.0 - cleaner screen (Simple / Advanced)
- New **Simple / Advanced** switch (top right). Simple shows only the basics; Advanced shows everything. Hidden controls keep their settings. Your choice is remembered.
- Patterns are now in two tabs: **Styles** (Arp, Flow, Bass, Motion) and **Melody** (Tune, Riff, My motif, Motif list). Nothing is cut off any more.
- Duplicate buttons removed: only one **Library** button; the two "Apply" buttons are now **Apply chords** and **Apply motif**.
- Chord extras (import MIDI chords, Chord Tree, Learn from MIDI) are in one **Chord tools** menu.
- GO / **New chords** / **New notes** have clearer names. Hover any control for a short help text.
- Based on v8.7. It does NOT contain the Session Builder (session.py) from v8.8.

### Build note
The exe is now built as a folder (`--onedir`, no UPX) to avoid false antivirus alarms. Download the artifact, unzip it, keep the whole `CalmComposer` folder together and run `CalmComposer.exe` inside it.
