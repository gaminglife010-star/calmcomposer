"""CalmComposer engine v2: procedural MIDI generator for calm piano,
piano + nature and relaxing lofi.  Pure Python, no dependencies.

Model: Settings (global) + 6 TrackCfg (one per track) + Sections (A-F).
A Section holds its chord progression and the notes of every track.
"""
import math
import random
import re
import struct
from dataclasses import dataclass, field, replace

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII"]
# Chord names use flats where musicians expect them (Bb, Eb, Ab, Db).
CHORD_NAMES = ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]

SCALES = {
    "Major": [0, 2, 4, 5, 7, 9, 11],
    "Minor": [0, 2, 3, 5, 7, 8, 10],
    "Dorian": [0, 2, 3, 5, 7, 9, 10],
    "Lydian": [0, 2, 4, 6, 7, 9, 11],
    "Pentatonic Major": [0, 2, 4, 7, 9],
    "Pentatonic Minor": [0, 3, 5, 7, 10],
}
PARENT = {"Pentatonic Major": "Major", "Pentatonic Minor": "Minor"}

_MAJOR = [[0, 5, 3, 4], [0, 4, 5, 3], [3, 4, 2, 5], [0, 2, 3, 4], [0, 3, 0, 4], [5, 3, 0, 4],
          [0, 2, 5, 4], [0, 5, 1, 4], [3, 0, 4, 5], [0, 3, 5, 4], [5, 2, 3, 0], [0, 4, 3, 0], [1, 4, 0, 5],
          [0, 2, 3, 0], [3, 5, 0, 4], [0, 4, 5, 2]]
_MINOR = [[0, 5, 2, 6], [0, 3, 6, 2], [0, 5, 3, 6], [0, 2, 5, 6], [0, 3, 4, 0], [5, 6, 0, 0],
          [0, 6, 5, 6], [0, 5, 6, 4], [0, 2, 6, 3], [5, 3, 0, 6], [0, 6, 3, 4], [0, 4, 5, 3], [0, 3, 2, 6],
          [0, 5, 2, 3]]
_DORIAN = [[0, 3, 0, 3], [0, 3, 6, 0], [0, 6, 3, 0], [0, 3, 2, 6]]
_LYDIAN = [[0, 1, 0, 1], [0, 1, 4, 0], [0, 4, 1, 0], [0, 1, 5, 0]]
PROGRESSIONS = {
    "Major": _MAJOR, "Pentatonic Major": _MAJOR,
    "Minor": _MINOR, "Pentatonic Minor": _MINOR,
    "Dorian": _DORIAN, "Lydian": _LYDIAN,
}

MODES = ["Melody", "Tune", "Arp", "Chord", "Ballad", "Flow", "Motion", "Rhythm", "Pad", "Strings", "Bass", "Drums"]

# General MIDI sounds that suit relaxing music (name -> 0-based program).
INSTRUMENTS = {
    "Acoustic Piano": 0, "Bright Piano": 1, "Electric Piano": 4, "Electric Piano 2": 5,
    "Celesta": 8, "Music Box": 10, "Vibraphone": 11, "Marimba": 12,
    "Nylon Guitar": 24, "Clean Guitar": 27, "Harp": 46, "Acoustic Bass": 32,
    "Finger Bass": 33, "Strings": 48, "Flute": 73, "New Age Pad": 88,
    "Warm Pad": 89, "Choir Pad": 91, "Halo Pad": 94,
}
PROGRAM_NAME = {v: k for k, v in INSTRUMENTS.items()}

PPQ = 480
NUM_TRACKS = 7

# tracks: (mode, program, octave, muted)
PRESETS = {
    "Calm Piano": dict(
        bpm=68, scale="Major", bars=8, bpb=4, npb=2, complexity=0.30, population=0.35,
        swing=0.0, humanize=0.4, sevenths=False,
        tracks=[("Melody", 0, 4, False), ("Arp", 0, 3, False), ("Bass", 32, 2, False),
                ("Pad", 89, 4, False), ("Chord", 0, 3, True), ("Drums", 0, 3, True)]),
    "Piano + Nature": dict(
        bpm=56, scale="Major", bars=8, bpb=4, npb=2, complexity=0.15, population=0.20,
        swing=0.0, humanize=0.5, sevenths=False,
        tracks=[("Melody", 0, 4, False), ("Chord", 0, 3, False), ("Bass", 32, 2, True),
                ("Pad", 89, 4, False), ("Arp", 0, 3, True), ("Drums", 0, 3, True)]),
    "Relaxing Lofi": dict(
        bpm=78, scale="Minor", bars=8, bpb=4, npb=2, complexity=0.45, population=0.40,
        swing=0.5, humanize=0.6, sevenths=True,
        tracks=[("Melody", 0, 4, False), ("Rhythm", 4, 3, False), ("Bass", 33, 2, False),
                ("Pad", 89, 4, True), ("Chord", 4, 3, True), ("Drums", 0, 3, False)]),
    "Slow Ballad Hands": dict(
        bpm=60, scale="Minor", bars=8, bpb=4, npb=2, complexity=0.20, population=0.25,
        swing=0.0, humanize=0.6, sevenths=False,
        progs=[[0, 6, 5, 4], [0, 5, 3, 4], [0, 3, 6, 4], [0, 2, 5, 6]],
        tracks=[("Ballad", 0, 3, False), ("Melody", 0, 4, True), ("Pad", 89, 4, False),
                ("Bass", 32, 2, True), ("Arp", 0, 3, True), ("Drums", 0, 3, True)]),
    "Sleep Ambient": dict(
        bpm=50, scale="Lydian", bars=8, bpb=4, npb=2, complexity=0.10, population=0.12,
        swing=0.0, humanize=0.5, sevenths=False,
        tracks=[("Melody", 10, 5, False), ("Pad", 88, 4, False), ("Chord", 0, 3, False),
                ("Bass", 32, 2, True), ("Arp", 0, 3, True), ("Drums", 0, 3, True)]),
}


def _mood(bpm, scale, cx, pop, tracks, progs=None, swing=0.0, hum=0.5, sev=False):
    return dict(bpm=bpm, scale=scale, bars=8, bpb=4, npb=2, complexity=cx, population=pop,
                swing=swing, humanize=hum, sevenths=sev, progs=progs, mood=True, tracks=tracks)


# Moods: scale + tempo + chord progressions + instruments chosen for the feeling.
# Progressions are 0-based scale degrees (0 = I/i, 3 = IV/iv, 4 = V/v, 5 = vi/VI ...).
PRESETS.update({
    "Happy": _mood(100, "Major", 0.50, 0.55, [
        ("Melody", 1, 4, False), ("Arp", 12, 3, False), ("Bass", 33, 2, False),
        ("Pad", 48, 4, False), ("Chord", 0, 3, True), ("Drums", 0, 3, False)],
        progs=[[0, 4, 5, 3], [0, 3, 4, 3], [0, 5, 3, 4], [3, 0, 4, 5]], swing=0.1, hum=0.4),
    "Sad": _mood(58, "Minor", 0.20, 0.20, [
        ("Melody", 0, 4, False), ("Chord", 0, 3, False), ("Bass", 32, 2, False),
        ("Pad", 48, 4, False), ("Arp", 0, 3, True), ("Drums", 0, 3, True)],
        progs=[[0, 5, 2, 6], [0, 6, 5, 6], [0, 3, 5, 4], [5, 6, 0, 0]], hum=0.6),
    "Hopeful": _mood(84, "Major", 0.35, 0.40, [
        ("Melody", 0, 4, False), ("Arp", 0, 3, False), ("Bass", 33, 2, False),
        ("Pad", 48, 4, False), ("Chord", 0, 3, True), ("Drums", 0, 3, True)],
        progs=[[5, 3, 0, 4], [0, 4, 5, 3], [3, 0, 4, 5], [0, 2, 3, 4]]),
    "Dreamy": _mood(62, "Lydian", 0.20, 0.25, [
        ("Melody", 8, 5, False), ("Arp", 46, 3, False), ("Bass", 32, 2, True),
        ("Pad", 89, 4, False), ("Chord", 0, 3, True), ("Drums", 0, 3, True)], sev=True),
    "Peaceful": _mood(60, "Pentatonic Major", 0.12, 0.15, [
        ("Melody", 73, 4, False), ("Chord", 0, 3, False), ("Bass", 32, 2, True),
        ("Pad", 88, 4, False), ("Arp", 0, 3, True), ("Drums", 0, 3, True)],
        progs=[[0, 3, 0, 4], [0, 5, 3, 0], [0, 4, 0, 3]]),
    "Melancholic": _mood(66, "Dorian", 0.30, 0.30, [
        ("Melody", 4, 4, False), ("Arp", 0, 3, False), ("Bass", 32, 2, False),
        ("Pad", 48, 4, False), ("Chord", 0, 3, True), ("Drums", 0, 3, True)], sev=True),
    "Mysterious": _mood(70, "Pentatonic Minor", 0.30, 0.25, [
        ("Melody", 10, 5, False), ("Pad", 94, 4, False), ("Chord", 4, 3, False),
        ("Bass", 32, 2, False), ("Arp", 0, 3, True), ("Drums", 0, 3, True)],
        progs=[[0, 5, 0, 6], [0, 2, 5, 2], [0, 6, 5, 6]], sev=True),
    "Romantic": _mood(72, "Major", 0.30, 0.35, [
        ("Melody", 0, 4, False), ("Arp", 46, 3, False), ("Bass", 32, 2, False),
        ("Pad", 48, 4, False), ("Chord", 0, 3, True), ("Drums", 0, 3, True)],
        progs=[[0, 5, 3, 4], [0, 2, 3, 4], [3, 4, 0, 5]], sev=True),
    "Nostalgic": _mood(76, "Major", 0.40, 0.40, [
        ("Melody", 11, 4, False), ("Rhythm", 5, 3, False), ("Bass", 33, 2, False),
        ("Pad", 89, 4, True), ("Chord", 0, 3, True), ("Drums", 0, 3, False)],
        progs=[[0, 5, 1, 4], [0, 2, 3, 3], [0, 5, 3, 4]], swing=0.3, sev=True),
    "Uplifting": _mood(96, "Major", 0.50, 0.55, [
        ("Melody", 1, 4, False), ("Arp", 12, 3, False), ("Bass", 33, 2, False),
        ("Pad", 48, 4, False), ("Chord", 0, 3, True), ("Drums", 0, 3, False)],
        progs=[[0, 4, 5, 3], [5, 3, 0, 4], [0, 3, 4, 4]], swing=0.1, hum=0.4),
    "Rainy Day": _mood(72, "Minor", 0.35, 0.30, [
        ("Melody", 0, 4, False), ("Rhythm", 4, 3, False), ("Bass", 33, 2, False),
        ("Pad", 89, 4, False), ("Chord", 0, 3, True), ("Drums", 0, 3, False)],
        progs=[[0, 5, 2, 6], [0, 3, 6, 2], [0, 5, 3, 6]], swing=0.4, sev=True),
})


def _plat(length, bpm, scale, cx, pop, tracks, progs=None, swing=0.0, hum=0.5, sev=False):
    d = _mood(bpm, scale, cx, pop, tracks, progs, swing, hum, sev)
    d.pop("mood")
    d["platform"] = True
    d["length"] = length      # suggested minutes: ~3 for Spotify singles, 30-60 for YouTube
    return d


# Platform presets: tuned for Spotify singles (about 3 min) and YouTube long videos.
PRESETS.update({
    "Sleep Music": _plat(60, 48, "Major", 0.08, 0.10, [
        ("Pad", 89, 4, False), ("Melody", 8, 5, False), ("Chord", 0, 3, False),
        ("Bass", 32, 2, False), ("Arp", 0, 3, True), ("Drums", 0, 3, True)],
        progs=[[0, 3, 0, 4], [0, 5, 3, 4], [0, 4, 3, 0]]),
    "Study Lofi": _plat(30, 74, "Minor", 0.40, 0.38, [
        ("Melody", 0, 4, False), ("Rhythm", 4, 3, False), ("Bass", 33, 2, False),
        ("Pad", 89, 4, True), ("Chord", 0, 3, True), ("Drums", 0, 3, False)],
        swing=0.45, hum=0.6, sev=True),
    "Meditation": _plat(30, 54, "Pentatonic Major", 0.10, 0.12, [
        ("Melody", 73, 4, False), ("Pad", 88, 4, False), ("Chord", 46, 3, False),
        ("Bass", 32, 2, True), ("Arp", 0, 3, True), ("Drums", 0, 3, True)],
        progs=[[0, 3, 0, 4], [0, 5, 0, 3]]),
    "Spa & Relax": _plat(30, 60, "Lydian", 0.20, 0.25, [
        ("Melody", 46, 4, False), ("Arp", 24, 3, False), ("Bass", 32, 2, False),
        ("Pad", 89, 4, False), ("Chord", 0, 3, True), ("Drums", 0, 3, True)], sev=True),
    "Rainy Cafe": _plat(30, 80, "Minor", 0.40, 0.35, [
        ("Melody", 0, 4, False), ("Rhythm", 4, 3, False), ("Bass", 32, 2, False),
        ("Pad", 89, 4, True), ("Chord", 0, 3, True), ("Drums", 0, 3, False)],
        progs=[[0, 3, 6, 2], [0, 5, 3, 4], [0, 2, 5, 6]], swing=0.45, hum=0.6, sev=True),
    "Healing Piano": _plat(3, 64, "Major", 0.30, 0.30, [
        ("Melody", 0, 4, False), ("Arp", 0, 3, False), ("Bass", 32, 2, True),
        ("Pad", 48, 4, False), ("Chord", 0, 3, True), ("Drums", 0, 3, True)],
        progs=[[0, 4, 5, 3], [5, 3, 0, 4], [0, 5, 3, 4]]),
    "Morning Calm": _plat(3, 76, "Major", 0.35, 0.40, [
        ("Melody", 24, 4, False), ("Arp", 0, 3, False), ("Bass", 32, 2, False),
        ("Pad", 89, 4, False), ("Chord", 0, 3, True), ("Drums", 0, 3, True)],
        progs=[[0, 4, 5, 3], [0, 3, 4, 3], [5, 3, 0, 4]]),
    "Focus Ambient": _plat(60, 58, "Dorian", 0.10, 0.12, [
        ("Pad", 94, 4, False), ("Chord", 4, 3, False), ("Melody", 11, 4, False),
        ("Bass", 32, 2, False), ("Arp", 0, 3, True), ("Drums", 0, 3, True)], sev=True),
})


@dataclass
class Note:
    start: float   # beats
    dur: float     # beats
    pitch: int
    vel: int


@dataclass
class TrackCfg:
    mode: str = "Melody"
    program: int = 0
    octave: int = 4
    vol: int = 100
    mute: bool = False
    solo: bool = False
    regen: int = 0
    pan: int = 64


@dataclass
class Settings:
    key: int = 0
    scale: str = "Major"
    bpm: int = 68
    bars: int = 8
    bpb: int = 4          # beats per bar
    npb: int = 2          # notes per beat (grid)
    complexity: float = 0.3
    population: float = 0.35
    swing: float = 0.0
    humanize: float = 0.4
    sevenths: bool = False
    flow: object = None    # style profile for the Flow piano mode
    vel_shift: int = 0     # preset-wide velocity offset (softer / stronger)
    clean: bool = False    # only real chord notes (no passing / colour tones)
    pedal: bool = True     # write sustain-pedal (CC64) events for piano tracks
    expr: bool = True      # write expression (CC11) swells for pad / strings in full tracks
    bass_style: str = "Off (generator)"   # named bass pattern for Bass tracks (BASS_STYLES)
    motion_feel: str = "Adagio"  # feel played by tracks whose type is Motion
    motion_no: int = 1           # 1-10 inside that family
    arp_style: str = "Off (generator)"    # named arpeggio pattern for Arp tracks
    flow_style: str = "Off (generator)"  # named pattern for Flow tracks (Learned = from the reference MIDI)
    riff: str = "Off"            # "Riff A - Lullaby" ... for Tune tracks
    motif_text: str = ""         # your own notes, e.g. "E5 F#5 A5 E5"
    motif_bars: str = ""         # bars where the motif plays, e.g. "3-4, 7-8"
    melody_style: str = "Off (generator)"  # how the Tune track shapes its melody (see MELODY_STYLES)
    style_strength: float = 0.8  # Flow: how often a bar copies the learned rhythm/contour of the reference
    rich: bool = False     # richer chords (9ths / maj7 / add9)
    auto_chords: bool = False      # Story: write the chords of every part by itself (see AUTO_FLAVOURS)
    auto_flavour: str = "Family"   # Family / Circle of fifths / 7th / 9th
    auto_mixed: bool = False       # a different flavour for each part (ignores auto_flavour)
    auto_full: bool = False        # also use Auto chords when no Custom plan is typed
    motif_seed: int = 0    # when set, the Tune motif comes from this seed (same tune across sections)
    progs: object = None   # optional list of progressions (a mood overrides the default)


@dataclass
class Section:
    bars: int
    bpb: int
    npb: int
    chords: list          # one Chord per bar, relative to the key
    notes: list = field(default_factory=list)   # one list[Note] per track
    seed: int = 1
    custom: bool = False  # True once the chords were typed / picked by hand
    final: bool = False   # last bar = held tonic chord (a real ending)
    var: int = 0          # accompaniment variation (chords, pad, bass, drums); the melody ignores it
    label: str = ""       # part name in a full track (Intro, Main A ...) - written as a MIDI marker
    kind: str = ""        # part role in a Story build (drives the expression curve)

    @property
    def total_beats(self):
        return self.bars * self.bpb


def scale_pitch(scale, idx, root):
    n = len(scale)
    return root + scale[idx % n] + 12 * (idx // n)


# Chord qualities as semitone intervals above the root.
QUALITIES = {
    "": (0, 4, 7), "m": (0, 3, 7), "dim": (0, 3, 6), "aug": (0, 4, 8),
    "sus2": (0, 2, 7), "sus4": (0, 5, 7), "6": (0, 4, 7, 9), "m6": (0, 3, 7, 9),
    "7": (0, 4, 7, 10), "maj7": (0, 4, 7, 11), "m7": (0, 3, 7, 10),
    "m7b5": (0, 3, 6, 10), "dim7": (0, 3, 6, 9), "add9": (0, 4, 7, 14), "madd9": (0, 3, 7, 14),
    "maj9": (0, 4, 7, 11, 14), "m9": (0, 3, 7, 10, 14),
}
_BY_INTERVALS = {v: k for k, v in QUALITIES.items()}
QUALITY_ALIASES = {
    "": "", "maj": "", "M": "", "major": "", "m": "m", "min": "m", "-": "m", "minor": "m",
    "dim": "dim", "o": "dim", "\u00b0": "dim", "aug": "aug", "+": "aug",
    "sus2": "sus2", "sus4": "sus4", "sus": "sus4", "6": "6", "m6": "m6", "min6": "m6",
    "7": "7", "dom7": "7", "maj7": "maj7", "M7": "maj7", "\u0394": "maj7", "\u03947": "maj7",
    "m7": "m7", "min7": "m7", "-7": "m7", "m7b5": "m7b5", "\u00f8": "m7b5", "\u00f87": "m7b5",
    "dim7": "dim7", "o7": "dim7", "add9": "add9", "madd9": "madd9", "m(add9)": "madd9", "maj9": "maj9", "M9": "maj9", "m9": "m9", "min9": "m9",
}
_FLATS = {"Db": 1, "Eb": 3, "Gb": 6, "Ab": 8, "Bb": 10, "Cb": 11, "Fb": 4, "E#": 5, "B#": 0}


@dataclass(frozen=True)
class Chord:
    root: int = 0   # semitones above the key (0-11), so chords follow the Key setting
    q: str = ""     # quality, a key of QUALITIES
    bass: int = -1  # slash-chord bass note, semitones above the key; -1 = the root (E/G# has bass 8 in key of E... see chord_label)


def bass_of(c):
    return c.root if c.bass < 0 else c.bass


_SHARP_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
_REL_MAJOR = {"Major": 0, "Minor": 3, "Dorian": 10, "Lydian": 7}


def uses_sharps(st):
    """Sharp keys (G D A E B F# C#) spell their chords with sharps (C#m, not Dbm)."""
    parent = PARENT.get(st.scale, st.scale)
    maj = (st.key + _REL_MAJOR.get(parent, 0)) % 12
    return maj in (7, 2, 9, 4, 11, 6, 1)


def chord_label(st, chord):
    names = _SHARP_NAMES if uses_sharps(st) else CHORD_NAMES
    name = names[(st.key + chord.root) % 12] + chord.q
    if chord.bass >= 0 and chord.bass != chord.root:
        name += "/" + names[(st.key + chord.bass) % 12]
    return name


def _note_pc(name):
    name = name.strip()
    if not name or name[0].upper() not in "ABCDEFG":
        return None
    n = name[0].upper()
    rest = name[1:]
    if rest[:1] in ("#", "\u266f"):
        n += "#"
        rest = rest[1:]
    elif rest[:1] in ("b", "\u266d"):
        n += "b"
        rest = rest[1:]
    if rest:
        return None
    if n in _FLATS:
        return _FLATS[n]
    return NOTE_NAMES.index(n) if n in NOTE_NAMES else None


def parse_chord(st, text):
    """'Am', 'F#m7', 'Bbmaj7', 'C/E' (slash = bass note) -> Chord relative to the key, or None."""
    parts = text.strip().split("/")
    t = parts[0]
    bass_pc = _note_pc(parts[1]) if len(parts) > 1 else None
    if not t or t[0].upper() not in "ABCDEFG":
        return None
    name = t[0].upper()
    rest = t[1:]
    if rest[:1] in ("#", "\u266f"):
        name += "#"
        rest = rest[1:]
    elif rest[:1] == "\u266d" or (rest[:1] == "b" and rest[1:2] not in ("5",) and name + "b" in _FLATS):
        name += "b"
        rest = rest[1:]
    if name in _FLATS:
        pc = _FLATS[name]
    elif name in NOTE_NAMES:
        pc = NOTE_NAMES.index(name)
    else:
        return None
    q = QUALITY_ALIASES.get(rest)
    if q is None:
        return None
    root = (pc - st.key) % 12
    bass = -1
    if bass_pc is not None and (bass_pc - st.key) % 12 != root:
        bass = (bass_pc - st.key) % 12
    return Chord(root, q, bass)


def parse_progression(st, text):
    """Split on spaces, commas, bars and arrows; returns (chords, bad_tokens)."""
    tokens = [x for x in re.split(r"[\s,|>\u2192]+", text.replace("-->", " ").replace("->", " ")) if x]
    chords, bad = [], []
    for tok in tokens:
        c = parse_chord(st, tok)
        (chords if c else bad).append(c if c else tok)
    return chords, bad


def degree_chord(st, deg, sevenths):
    """Diatonic chord on a scale degree of the (parent) scale, as a Chord."""
    parent = SCALES[PARENT.get(st.scale, st.scale)]
    ks = (0, 2, 4, 6) if sevenths else (0, 2, 4)
    pcs = [scale_pitch(parent, deg + k, 0) for k in ks]
    q = _BY_INTERVALS.get(tuple(p - pcs[0] for p in pcs), "")
    return Chord(pcs[0] % 12, q)


def diatonic_chords(st):
    return [degree_chord(st, d, st.sevenths) for d in range(7)]


def nearest_degree(scale, root):
    """Index of the scale tone closest to a pitch class (used by the melody)."""
    best, best_d = 0, 99
    for i, p in enumerate(scale):
        d = min((p - root) % 12, (root - p) % 12)
        if d < best_d:
            best, best_d = i, d
    return best


def voicing(st, chord, base, triad_only=False, inv=0):
    r = base + chord.root
    iv = QUALITIES[chord.q]
    notes = [r + i for i in (iv[:3] if triad_only else iv)]
    for _ in range(inv):            # inversion: lift the lowest note an octave
        notes.append(notes.pop(0) + 12)
    while max(notes) > base + 24:
        notes = [n - 12 for n in notes]
    return notes


def chord_name_for(st, chord):
    return chord_label(st, chord)


def channel_of(i, cfg):
    return 9 if cfg.mode == "Drums" else i


def audible(tracks):
    solos = any(t.solo for t in tracks)
    return [(t.solo if solos else not t.mute) for t in tracks]


def _clean_notes(notes, st, degrees, bpb):
    """Clean mode: move every note that is not a note of its bar's chord to the nearest chord note."""
    seen, out = set(), []
    for n in notes:
        ch = degrees[int(n.start // bpb) % len(degrees)]
        tones = {(st.key + ch.root + i) % 12 for i in QUALITIES[ch.q]}
        if n.pitch % 12 not in tones:
            for d in (1, -1, 2, -2, 3, -3):
                if (n.pitch + d) % 12 in tones:
                    n.pitch += d
                    break
        k = (round(n.start, 4), n.pitch)
        if k in seen:
            continue
        seen.add(k)
        out.append(n)
    return out


BREATH_MODES = ("Flow", "Melody", "Arp", "Rhythm", "Ballad")


def _breathe(notes, cfg, bars, bpb, final, rng):
    """Leave a little room at the end of each 4-bar phrase (and a bigger one every 8 bars):
    short notes in the last beats are dropped, held chords always stay."""
    if cfg.mode not in BREATH_MODES or bars < 4:
        return notes
    out = []
    for n in notes:
        bar = int(n.start // bpb)
        pos = n.start - bar * bpb
        if n.dur < bpb * 0.8 and not (final and bar >= bars - 1):
            if bar % 8 == 7:
                if pos >= bpb - 2.5 and rng.random() < 0.85:
                    continue
            elif bar % 4 == 3:
                if pos >= bpb - 1.5 and rng.random() < 0.75:
                    continue
        out.append(n)
    return out or notes


# velocity (low, typical, high) per role - soft, relaxing playing
ROLE_VEL = {"Pad": (25, 36, 48), "Strings": (25, 38, 50), "Chord": (36, 46, 58), "Arp": (36, 46, 58),
            "Rhythm": (36, 46, 58), "Flow": (36, 46, 58), "Bass": (40, 50, 60),
            "Ballad": (40, 52, 68), "Melody": (46, 58, 72), "Tune": (46, 58, 72)}


def gen_track(st, cfg, degrees, rng, bpb, npb, final=False):
    notes = _gen_track_raw(st, cfg, degrees, rng, bpb, npb, final)
    notes = _breathe(notes, cfg, len(degrees), bpb, final, random.Random(rng.random()))
    if getattr(st, "clean", False) and cfg.mode != "Drums":
        notes = _clean_notes(notes, st, degrees, bpb)
    if cfg.mode == "Motion":
        notes = _trim_same_pitch(notes)
    if cfg.mode in ("Tune", "Melody") and st.motif_text.strip():
        notes = _apply_motif(notes, st, len(degrees), bpb)
    r = ROLE_VEL.get(cfg.mode)
    if not r or not notes:
        return notes
    lo, mid, hi = r
    sh = getattr(st, "vel_shift", 0)
    m = sum(n.vel for n in notes) / float(len(notes))
    for n in notes:
        v = mid + sh + (n.vel - m) * 0.75
        n.vel = int(max(max(1, lo + sh), min(hi + sh + 3, v)))
    return notes


def eff_vel(vel, cfg):
    return max(1, min(127, int(vel * cfg.vol / 100.0)))


# ---- generation --------------------------------------------------------------------

def gen_chords(st, rng, bars):
    pool = st.progs or PROGRESSIONS[st.scale]
    prog = rng.choice(pool)
    degrees = [prog[i % len(prog)] for i in range(bars)]
    if bars > 4 and len(pool) > 1:
        # every 4-bar block after the first gets a related but different progression
        prev = prog
        for b0 in range(4, bars, 4):
            others = [p for p in pool if p != prev and p[0] == prev[0]] or [p for p in pool if p != prev]
            nxt = rng.choice(others)
            prev = nxt
            for i in range(b0, min(bars, b0 + 4)):
                degrees[i] = nxt[(i - b0) % len(nxt)]
    degrees[-1] = 0
    out = [degree_chord(st, d, st.sevenths) for d in degrees]
    if st.rich:
        out = [_enrich(c, rng) for c in out]
    return out


def _enrich(c, rng):
    """Swap a plain triad / 7th for a softer, richer colour chord."""
    if c.q in ("", "maj7", "7"):
        q = rng.choice(("maj9", "add9", "maj7", "6")) if c.q != "7" else "7"
    elif c.q in ("m", "m7"):
        q = rng.choice(("m9", "m7", "madd9"))
    else:
        return c
    return Chord(c.root, q)


def _track_rng(seed, i, cfg, var=0):
    v = 0 if cfg.mode in ("Melody", "Arp", "Tune") else var
    return random.Random(seed * 131 + i * 17 + cfg.regen * 7919 + v * 104729)


MELODY_STYLES = ["Off (generator)", "Call & Response", "Slow stepwise", "Sparse", "Arc", "Sequence", "Lullaby",
                 "Echo", "Pulse", "Wave", "Falling"]


def _melody_style(style, st, degrees, rng, bpb, base, add):
    """Melody shapes for the Tune track. Notes are scale steps around each bar's chord, so they always fit."""
    import math
    mel = SCALES[st.scale]
    bars = len(degrees)
    f = bpb / 4.0
    mrng = random.Random(st.motif_seed * 7919 + 13) if st.motif_seed else random.Random(rng.random())

    def fold(p, lo=-5, hi=24):
        while p > base + hi:
            p -= 12
        while p < base + lo:
            p += 12
        return p

    def P(bi, o):
        return fold(scale_pitch(mel, nearest_degree(mel, degrees[bi].root) + o, base), -2, 12)

    def V(x=60):
        return x + rng.randrange(0, 7)

    def snap(o, tones=(0, 2, 4, 7)):
        return min(tones, key=lambda c: abs(c - o))

    def end(bi):
        add(bi * bpb, max(1.0, bpb * 0.9), P(bi, 0), 56)

    def walk(o, n, lo=-3, hi=7, moves=(-1, 1, -1, 1, 2, -2)):
        out = []
        for _ in range(n):
            o = max(lo, min(hi, o + mrng.choice(moves)))
            out.append(o)
        return out

    cells = [[(0, 3.0), (3, 1.0)], [(0, 1.5), (1.5, 1.5), (3, 1.0)], [(0.5, 1.0), (1.5, 1.0), (2.5, 1.5)],
             [(0, 2.0), (2, 2.0)], [(1, 1.5), (2.5, 1.5)], [(0, 1.0), (1, 1.0), (2, 2.0)],
             [(0, 1.5), (2, 2.0)], [(0, 1.0), (1.5, 0.5), (2, 2.0)]]
    cells = [[(a * f, d * f) for a, d in c] for c in cells]

    def put(bi, cell, offs, vel=60, shift=0):
        for (s0, d0), o in zip(cell, offs):
            if s0 < bpb - 0.01:
                add(bi * bpb + s0, min(d0, bpb - s0) * 0.95, P(bi, o + shift), V(vel))

    if style == "Call & Response":
        ca, cb = mrng.choice(cells), mrng.choice(cells)
        oa = walk(mrng.choice([0, 2, 4]), len(ca))
        ob = walk(oa[-1], len(cb))
        for bi in range(bars):
            pos, ph = bi % 4, bi // 4
            if bi == bars - 1:
                end(bi)
            elif pos == 0:
                put(bi, ca, oa)                                   # the call
            elif pos == 1:
                q = ob[:-1] + [(1, 3, 1, 4)[ph % 4]]               # ends open: a question
                put(bi, cb, q)
            elif pos == 2:
                put(bi, ca, oa, shift=-1 if ph % 2 == 0 else 1)   # the answer starts like the call
            else:
                put(bi, cb, ob[:-1] + [0], vel=58)                # and ends settled
    elif style == "Slow stepwise":
        o = mrng.choice([0, 2, 4])
        d = 1
        for bi in range(bars):
            if bi == bars - 1:
                end(bi)
                continue
            n = 2 if (bi % 3) else 4
            for k in range(n):
                t = k * bpb / float(n)
                if k == 0 and rng.random() < 0.6:
                    o = snap(o, (0, 2, 4))
                else:
                    if rng.random() < 0.18:
                        d = -d
                    if o >= 6:
                        d = -1
                    if o <= -2:
                        d = 1
                    o += d if rng.random() < 0.85 else 0
                add(bi * bpb + t, bpb / float(n) * 0.97, P(bi, o), V(56))
    elif style == "Sparse":
        for bi in range(bars):
            if bi == bars - 1:
                end(bi)
                continue
            if bi > 0 and rng.random() < 0.22:
                continue
            o = rng.choice((0, 2, 4, 4, 7))
            t = rng.choice((0.0, 0.0, 1.0 * f))
            add(bi * bpb + t, min(bpb - t, rng.uniform(2.5, 3.6) * f), P(bi, o), V(54))
            if rng.random() < 0.35:
                t2 = 2.5 * f
                add(bi * bpb + t2, min(bpb - t2, 1.4 * f), P(bi, snap(o + rng.choice((-1, 1, 2)))), V(48))
    elif style == "Arc":
        for bi in range(bars):
            pos, ph = bi % 4, bi // 4
            if bi == bars - 1:
                end(bi)
                continue
            if pos == 3:
                add(bi * bpb, bpb * 0.85, P(bi, 2 if ph % 2 == 0 else 0), 56)
                continue
            tgt = (0, 2, 4, 2)[pos] if ph % 2 == 0 else (0, 3, 5, 1)[pos]
            for k, (t, d) in enumerate(((0.0, 1.5), (1.5, 1.0), (2.5, 1.5))):
                o = tgt + (-1, 0, 1)[k] if pos < 2 else tgt + (1, 0, -1)[k]
                add(bi * bpb + t * f, d * f * 0.95, P(bi, o), V(58))
    elif style == "Sequence":
        shape = mrng.choice(([0, 1, 2], [0, 2, 1], [2, 1, 0], [0, 1, 0]))
        for bi in range(bars):
            pos, ph = bi % 4, bi // 4
            if bi == bars - 1:
                end(bi)
                continue
            if pos == 3:
                add(bi * bpb, bpb * 0.85, P(bi, 0 if ph % 2 else 2), 56)
                continue
            sh = pos * (1 if ph % 2 == 0 else -1)
            for k, (t, d) in enumerate(((0.0, 1.0), (1.0, 1.0), (2.0, 2.0))):
                add(bi * bpb + t * f, d * f * 0.95, P(bi, 2 + shape[k] + sh), V(58))
    elif style == "Lullaby":
        pent = [0, 2, 4, 7, 9] if st.scale != "Minor" else [0, 3, 5, 7, 10]
        rhythm = mrng.choice(([(0, 1.5), (1.5, 0.5), (2, 2.0)], [(0, 1.0), (1, 1.0), (2, 2.0)],
                              [(0, 1.5), (1.5, 1.5), (3, 1.0)]))
        rhythm = [(a * f, d * f) for a, d in rhythm]
        idx = mrng.choice([5, 6, 7])
        pat = []
        for _ in range(2):
            bar = []
            for _r in rhythm:
                idx = max(3, min(10, idx + mrng.choice([-1, 1, -1, 1, 2, -2])))
                bar.append(idx)
            pat.append(bar)
        for bi in range(bars):
            if bi == bars - 1:
                add(bi * bpb, max(1.0, bpb * 0.9), fold(base + pent[0], -2, 12), 56)
                continue
            if bi % 4 == 3:
                add(bi * bpb, bpb * 0.85, fold(base + pent[pat[1][-1] % 5] + 12 * (pat[1][-1] // 5), -2, 12), 54)
                continue
            for (s0, d0), ix in zip(rhythm, pat[bi % 2]):
                if s0 < bpb - 0.01:
                    p = base + pent[ix % 5] + 12 * (ix // 5) - 12
                    add(bi * bpb + s0, min(d0, bpb - s0) * 0.95, fold(p, -2, 12), V(58))
    elif style == "Echo":
        for bi in range(bars):
            if bi == bars - 1:
                end(bi)
                continue
            for t in (0.0, 2.0 * f):
                if t > 0 and rng.random() < 0.3:
                    continue
                o = rng.choice((0, 2, 4, 4, 7))
                p = P(bi, o)
                add(bi * bpb + t, 1.0 * f, p, V(60))
                if p + 12 <= base + 26:
                    add(bi * bpb + t + 1.0 * f, 1.0 * f, p + 12, 34 + rng.randrange(0, 6))   # soft echo
    elif style == "Pulse":
        pat = mrng.choice(([0, 2, 4, 2], [0, 4, 2, 4], [2, 0, 2, 4]))
        for bi in range(bars):
            if bi == bars - 1:
                end(bi)
                continue
            for k in range(bpb):
                o = pat[k % 4]
                add(bi * bpb + k, 0.9, P(bi, o), V(60 if k == 0 else 48))
    elif style == "Wave":
        period = max(4, min(16, bars)) * bpb
        for bi in range(bars):
            if bi == bars - 1:
                end(bi)
                continue
            for t in (0.0, 2.0 * f):
                x = bi * bpb + t
                o = int(round(2.5 * math.sin(2 * math.pi * x / period) + 2.0))
                if t == 0:
                    o = snap(o, (0, 2, 4))
                add(bi * bpb + t, 2.0 * f * 0.97, P(bi, o), V(56))
    elif style == "Falling":
        for bi in range(bars):
            pos = bi % 4
            if bi == bars - 1:
                end(bi)
                continue
            if pos == 0:
                o = 6 if (bi // 4) % 2 == 0 else 5
            if pos == 3:
                add(bi * bpb, bpb * 0.85, P(bi, 0), 56)
                continue
            n = 2 if pos else 3
            for k in range(n):
                add(bi * bpb + k * bpb / float(n), bpb / float(n) * 0.96, P(bi, o), V(58))
                o = max(0, o - (1 if rng.random() < 0.8 else 0))


# ---- named patterns: Arp styles, Flow styles, Riffs A-Z, your own Motif ---------------------

ARP_STYLES = ["Off (generator)", "Up", "Down", "Up-Down", "Thumb Up", "Alberti", "Rolling", "Converge", "Diverge",
              "Waltz", "Heartbeat"]


def arp_pattern(style, L, bpb, npb):
    """Index into the chord's tones for every slot of a bar (None = rest)."""
    slots = bpb * npb
    top = L - 2 if L > 3 else L - 1          # highest real chord note (L-1 is the octave of the root)
    mid = max(1, L // 2 - 1)
    out = []
    for i in range(slots):
        if style == "Up":
            ix = i % L
        elif style == "Down":
            ix = L - 1 - (i % L)
        elif style == "Up-Down":
            seq = list(range(L)) + list(range(L - 2, 0, -1))
            ix = seq[i % len(seq)]
        elif style == "Thumb Up":
            ix = 0 if i % 2 == 0 else 1 + ((i // 2) % (L - 1))
        elif style == "Alberti":
            ix = (0, top, mid, top)[i % 4]
        elif style == "Rolling":
            ix = (0, 1, 2, 1)[i % 4] % L
        elif style == "Converge":
            order = []
            lo_, hi_ = 0, L - 1
            while lo_ <= hi_:
                order.append(lo_)
                if hi_ != lo_:
                    order.append(hi_)
                lo_, hi_ = lo_ + 1, hi_ - 1
            ix = order[i % len(order)]
        elif style == "Diverge":
            order = []
            lo_ = hi_ = L // 2
            order.append(lo_)
            while lo_ > 0 or hi_ < L - 1:
                lo_, hi_ = max(0, lo_ - 1), min(L - 1, hi_ + 1)
                for x in (lo_, hi_):
                    if x not in order:
                        order.append(x)
            ix = order[i % len(order)]
        elif style == "Waltz":
            ix = 0 if i % (3 * npb) == 0 else 1 + (i // npb) % 2
        elif style == "Heartbeat":
            ix = 0 if i == 0 else (L - 1 if i == slots // 2 else None)
        else:
            ix = i % L
        out.append(ix)
    return out


FLOW_PATTERNS = {
    "Run Up": [0, 1, 2, 3, 4, 5, 6, 7], "Run Down": [7, 6, 5, 4, 3, 2, 1, 0],
    "Wave": [0, 1, 2, 3, 4, 3, 2, 1], "Rolling": [0, 2, 1, 3, 2, 3, 1, 2],
    "Alberti": [0, 4, 2, 4, 0, 4, 2, 4], "Thumb Up": [0, 1, 0, 2, 0, 3, 0, 4],
    "Passage": [0, 1, 2, 3, 4, 5, 4, 3], "Gentle Rise": [0, None, 1, None, 2, None, 3, None],
    "Sparse Drops": [3, None, 2, 4, None, None, 2, None], "Cascade": [7, 6, 5, 4, 3, 2, 1, 0],
}
FLOW_STYLES = ["Off (generator)"] + list(FLOW_PATTERNS)
_OFFS = ("Off (generator)", "Off", "Random", "Learned", "Motif", "")

# (letter, name, archetype) - archetype = i % 8: lullaby, raindrop, sunrise, jazzy, waltz, cinematic, folk, ambient
_RIFF_NAMES = ["Lullaby", "Raindrop", "Sunrise", "Velvet Jazz", "Waltz Moon", "Horizon", "Meadow", "Mist",
               "Cradle", "Dewdrop", "Dawn", "Lantern", "Music Box", "Skyline", "Orchard", "Fog",
               "Hush", "Puddle", "Morning", "Twilight", "Lazy Waltz", "Voyage", "Willow", "Haze", "Yawn", "Zen"]
RIFFS = ["Off"] + ["Riff %s - %s" % (chr(65 + i), n) for i, n in enumerate(_RIFF_NAMES)]


def riff_spec(name):
    """A 2-bar riff for 'Riff X - Name' as [(beat, length, scale_step_offset)] in 4/4 beats. Always the same for the same letter."""
    i = ord(name[5]) - 65
    r = random.Random(i * 7919 + 31)
    a = i % 8
    o = r.choice([0, 1, 2, 3, 4])
    if a == 0:     # lullaby: rocking dotted rhythm, small steps
        ev = []
        for b in (0, 4):
            for t, d in ((0, 1.5), (1.5, 0.5), (2, 2.0)):
                o = max(0, min(6, o + r.choice([-1, 1, 1, -2, 2])))
                ev.append((b + t, d, o))
    elif a == 1:   # raindrop: high, short, lots of space
        ev = []
        for b, ts in ((0, (0.5, 2.0, 3.0)), (4, (1.0, 2.5))):
            for t in ts:
                ev.append((b + t, 0.75, r.choice([4, 5, 6, 7])))
    elif a == 2:   # sunrise: slow climb
        ev = [(0, 2.0, o), (2, 2.0, o + 1), (4, 2.0, o + 2), (6, 2.0, o + 4)]
    elif a == 3:   # jazzy: off-beat, colourful steps
        ev = [(0.5, 1.0, 1), (1.5, 0.5, 4), (2.5, 1.5, 2), (4.5, 1.0, 6), (5.5, 0.5, 4), (6.5, 1.5, 3)]
        ev = [(t, d, x + r.choice([0, 0, 1])) for t, d, x in ev]
    elif a == 4:   # waltz: groups of three
        ev = [(0, 1.0, 0), (1, 1.0, 1), (2, 2.0, 2), (4, 1.0, 2), (5, 1.0, 1), (6, 2.0, 0)]
        ev = [(t, d, x + o % 3) for t, d, x in ev]
    elif a == 5:   # cinematic: long held notes
        ev = [(0, 4.0, 4 + r.choice([0, 1])), (4, 3.0, 5), (7, 1.0, 4)]
    elif a == 6:   # folk: steady quarter notes
        up = r.random() < 0.5
        ev = [(t, 1.0, (o + k) if up else (o + 4 - k)) for k, t in enumerate((0, 1, 2, 3))]
        ev += [(4 + t, 1.0 if k < 3 else 2.0, ((o + 4 - k) if up else (o + k))) for k, t in enumerate((0, 1, 2, 3))]
        ev = [(t, d, x) for t, d, x in ev if t < 7.5]
    else:          # ambient: single very long notes
        ev = [(0, 4.0, 4 + r.choice([0, 2])), (4, 4.0, 2 + r.choice([0, 1]))]
    return ev


def _riff_melody(name, st, degrees, rng, bpb, base, add):
    mel = SCALES[st.scale]
    bars = len(degrees)
    f = bpb / 4.0
    spec = riff_spec(name)

    def fold(p):
        while p > base + 12:
            p -= 12
        while p < base - 2:
            p += 12
        return p

    def play(bi, ev_bar, shift=0):
        for t, d, o in spec:
            if int(t // 4) != ev_bar:
                continue
            tt = (t - ev_bar * 4) * f
            if tt >= bpb - 0.01:
                continue
            dm = nearest_degree(mel, degrees[bi].root)
            add(bi * bpb + tt, min(d * f, bpb - tt) * 0.95, fold(scale_pitch(mel, dm + o + shift, base)),
                58 + rng.randrange(0, 7))

    for bi in range(bars):
        pos, ph = bi % 4, bi // 4
        dm = nearest_degree(mel, degrees[bi].root)
        if bi == bars - 1:
            add(bi * bpb, max(1.0, bpb * 0.9), fold(scale_pitch(mel, dm, base)), 56)
        elif pos in (0, 1):
            play(bi, pos)
        elif pos == 2:
            play(bi, 0, shift=1 if ph % 2 == 0 else -1)      # the riff again, a step away
        else:
            add(bi * bpb, bpb * 0.85, fold(scale_pitch(mel, dm + (2 if ph % 2 == 0 else 0), base)), 54)


_NOTE_RE = re.compile(r"^([A-Ga-g])([#b]?)(-?\d)(?::(\d+(?:\.\d+)?))?$")
_REST_RE = re.compile(r"^(?:[rR]|\.)(?::(\d+(?:\.\d+)?))?$")
_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def parse_motif(text):
    """'E5 F#5 A5:2 r E5' (or 'E5 - F#5 - A5 - E5') -> ([(start_beat, length_beats|None, midi_pitch|None)], bad_tokens).
    Each note is 1 beat unless you add :beats (E5:2). 'r' is a rest; dashes and arrows only separate notes. The last note rings to the end of the bar."""
    events, bad, t = [], [], 0.0
    for ch_ in "\u2013\u2014\u2192>|,;":
        text = text.replace(ch_, " ")
    text = re.sub(r"(?<=[0-9A-Za-z#])-(?=[A-Ga-g][#b]?\d)", " ", text)
    toks = [x for x in text.split() if x and x != "-"]
    for k, tok in enumerate(toks):
        m = _NOTE_RE.match(tok)
        rm = _REST_RE.match(tok)
        if m:
            pc = _PC[m.group(1).upper()] + (1 if m.group(2) == "#" else -1 if m.group(2) == "b" else 0)
            p = 12 * (int(m.group(3)) + 1) + pc
            d = float(m.group(4)) if m.group(4) else None
            events.append((t, d, p))
            t += d if d else 1.0
        elif rm:
            t += float(rm.group(1)) if rm.group(1) else 1.0
        else:
            bad.append(tok)
    return events, bad


def parse_bar_list(text, bars):
    """'3-4, 7-8' -> sorted 0-based bar indexes; empty text = bars 3-4 of every 4-bar phrase."""
    out = set()
    for part in re.split(r"[\s,;]+", text.strip()):
        if not part:
            continue
        try:
            if "-" in part:
                a, b = part.split("-", 1)
                out.update(range(int(a) - 1, int(b)))
            else:
                out.add(int(part) - 1)
        except ValueError:
            pass
    if not text.strip():
        out = set(b for b in range(bars) if b % 4 in (2, 3))
    return sorted(b for b in out if 0 <= b < bars)


def motif_warnings(st, text):
    """Plain-language problems with a typed motif (unknown words, notes outside the key)."""
    ev, bad = parse_motif(text)
    out = []
    if bad:
        out.append("Not understood: " + " ".join(bad))
    scale = set((st.key + x) % 12 for x in SCALES[st.scale])
    off = sorted(set(NOTE_NAMES[p % 12] for _, _, p in ev if p is not None and p % 12 not in scale))
    if off:
        out.append("Outside %s %s: %s (may sound off)" % (NOTE_NAMES[st.key], st.scale, " ".join(off)))
    return out


MOTIF_PRESETS = [
    ("Bird Song", "5 6 8 5"), ("Lullaby Sigh", "3 2 1:2"), ("Rising Hope", "1 2 3 5:2"),
    ("Falling Rain", "5 4 3 2 1:2"), ("Little Bell", "8 5 8 r 5 3:2"), ("Gentle Wave", "3 5 4 3 2:2"),
    ("Sunrise Steps", "1 3 5 8:2"), ("Moon Walk", "5 3 4 2 3:2"), ("Question", "1 2 3 2"),
    ("Answer", "3 2 1:3"), ("Heartbeat", "1:2 5:2"), ("Wind Chime", "8 6 5 3 5 6:2"),
    ("Dewdrop", "5 r 3 r 1:2"), ("Calm Fifth", "1 5 1:2"), ("Cradle", "5 5 6 5 3:2"),
    ("Lantern", "3 5 6 5 3 r 2:2"),
]
MOTIF_NAMES = [n for n, _ in MOTIF_PRESETS]


def motif_preset_text(st, name):
    """Scale-degree motif -> note names in the current key (so it always fits)."""
    scale = SCALES[st.scale]
    tonic = 60 + st.key % 12
    out = []
    for n, txt in MOTIF_PRESETS:
        if n != name:
            continue
        for tok in txt.split():
            d = tok.split(":")
            if d[0] == "r":
                out.append(tok)
                continue
            p = scale_pitch(scale, int(d[0]) - 1, tonic)
            nm = NOTE_NAMES[p % 12] + str(p // 12 - 1)
            out.append(nm + (":" + d[1] if len(d) > 1 else ""))
    return " ".join(out)


def _apply_motif(notes, st, bars, bpb):
    ev, _bad = parse_motif(st.motif_text)
    ev = [e for e in ev if e[2] is not None and 0 <= e[2] <= 127]
    if not ev:
        return notes
    starts = parse_bar_list(st.motif_bars, bars)
    if not starts:
        return notes
    length = max(t + (d or 1.0) for t, d, _ in ev)
    span = max(1, int(math.ceil(length / float(bpb))))
    cut = set()
    for b in starts:
        cut.update(range(b, min(bars, b + span)))
    notes = [n for n in notes if int(n.start // bpb) not in cut]
    total = bars * bpb
    for b in starts:
        for k, (t, d, p) in enumerate(ev):
            s0 = b * bpb + t
            if s0 >= total:
                continue
            if d is None:
                d = max(1.0, (b * bpb + bpb) - s0) if k == len(ev) - 1 else 1.0
            notes.append(Note(s0, max(0.2, min(d, total - s0)) * 0.97, p, 62 if k == 0 else 56))
    notes.sort(key=lambda n: n.start)
    return notes


# ---- Motions: named piano patterns by feel (our own patterns, same every time) ----------------

MOTION_FEELS = ["Off", "Adagio", "Espressivo", "Moderato", "Vivace", "Dynamic", "Jazz Soft", "Jazz Swing",
                "Emotive", "Avant Garde"]
MOTION_NUMBERS = [str(i) for i in range(1, 11)]
_CT = [0, 2, 4, 7, 9, 11, 14, 16, 18]      # chord-tone index -> scale steps (for the Tune track)


def _motion_two_bars(feel, no):
    """Two 4/4 bars of events (beat, length, chord-tone index 0-8, velocity)."""
    r = random.Random(MOTION_FEELS.index(feel) * 1009 + no * 7919)

    def walk(n, lo, hi, start, up=0.55):
        out, x = [], start
        for _ in range(n):
            out.append(x)
            x = x + (r.choice((1, 1, 2)) if r.random() < up else -r.choice((1, 1, 2)))
            x = max(lo, min(hi, x))
        return out

    def vv(a, b):
        return r.randrange(a, b + 1)

    bars = []
    for b in (0, 1):
        ev = []
        if feel == "Adagio":
            ts = sorted(set([0.0] + r.sample([1.0, 1.5, 2.0, 2.5, 3.0], r.choice((2, 3)))))
            ix = walk(len(ts), 0, 5, r.choice((0, 1, 2)))
            for k, t in enumerate(ts):
                nxt = ts[k + 1] if k + 1 < len(ts) else 4.0
                ev.append((t, min(4.0, nxt - t + 1.0), ix[k], vv(52, 56) if k == 0 else vv(42, 50)))
        elif feel == "Espressivo":
            if b == 0:        # a swell that climbs
                n = r.choice((4, 5, 6, 7))
                ts = sorted(set([0.0] + r.sample([0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5], n - 1)))
                x = r.choice((0, 0, 1))
                for k, t in enumerate(ts):
                    nxt = ts[k + 1] if k + 1 < len(ts) else 4.0
                    ev.append((t, min(2.0, nxt - t + 0.7), min(8, x), 40 + int(22.0 * k / max(1, len(ts) - 1))))
                    x += r.choice((1, 1, 2))
            else:             # and falls back
                n = r.choice((3, 4, 5))
                ts = sorted(set([0.0] + r.sample([1.0, 1.5, 2.0, 2.5, 3.0], n - 1)))
                x = r.choice((4, 5, 6))
                for k, t in enumerate(ts):
                    nxt = ts[k + 1] if k + 1 < len(ts) else 4.0
                    ev.append((t, min(2.5, nxt - t + 0.8), max(0, x), 60 - int(16.0 * k / max(1, len(ts) - 1))))
                    x -= r.choice((1, 2, 2))
        elif feel == "Moderato":
            base = walk(8, 0, 6, r.choice((0, 1)), 0.6)
            for k in range(8):
                if b == 1 and k in (3, 6) and r.random() < 0.5:
                    continue
                ev.append((k * 0.5, 0.95, base[k], 56 if k % 2 == 0 else 44))
        elif feel == "Vivace":
            ix = walk(8, 2, 8, r.choice((2, 3, 4)), 0.55)
            for k in range(8):
                if k > 0 and r.random() < 0.25:
                    continue
                ev.append((k * 0.5, 0.45, ix[k], vv(36, 48)))
        elif feel == "Dynamic":
            if b == 0:
                ev.append((0.0, 2.0, 0, 62))
                ix = walk(6, 2, 6, 2, 0.7)
                for k in range(6):
                    ev.append((1.0 + k * 0.5, 0.8, ix[k], 44 + k * 3))
            else:
                ts = sorted(r.sample([2.0, 2.5, 3.0, 3.5], r.choice((2, 3))))
                ev.append((0.0, 2.0, r.choice((0, 0, 1)), 52))
                for t in ts:
                    ev.append((t, 1.0, r.choice((1, 2, 3, 4)), vv(42, 48)))
        elif feel == "Jazz Soft":
            ts = sorted(set([r.choice((0.0, 0.5))] + r.sample([1.5, 2.0, 2.5, 3.5], r.choice((2, 3)))))
            ix = [r.choice((0, 2, 3, 4, 5, 6)) for _ in ts]
            for k, t in enumerate(ts):
                nxt = ts[k + 1] if k + 1 < len(ts) else 4.0
                ev.append((t, min(1.8, max(0.5, nxt - t)), ix[k], vv(40, 54)))
        elif feel == "Jazz Swing":
            pos = [k + o for k in range(4) for o in (0.0, 0.66)]
            keep = [p for i, p in enumerate(pos) if i == 0 or r.random() < 0.7]
            ix = walk(len(keep), 0, 6, r.choice((0, 2)), 0.5)
            for k, t in enumerate(keep):
                ev.append((t, 0.5, ix[k], 54 if t % 1 == 0 else 46))
        elif feel == "Emotive":
            pk = r.choice((4, 5, 6))
            if b == 0:
                rh = r.choice(([(0.0, 1.5), (1.5, 0.5), (2.0, 1.0), (3.0, 1.0)],
                               [(0.0, 1.0), (1.0, 1.0), (2.0, 1.5), (3.5, 0.5)],
                               [(0.0, 2.0), (2.0, 1.0), (3.0, 1.0)],
                               [(0.0, 1.5), (1.5, 1.5), (3.0, 1.0)]))
                ix = [r.choice((0, 0, 1))]
                for _ in rh[1:-1]:
                    ix.append(min(pk - 1, ix[-1] + r.choice((1, 1, 2))))
                ix.append(pk)
                ev = [(t, d, i_, 46 + k * 4) for k, ((t, d), i_) in enumerate(zip(rh, ix))]
            else:
                rh = r.choice(([(0.0, 2.0), (2.0, 1.0), (3.0, 1.0)], [(0.0, 1.5), (1.5, 1.5), (3.0, 1.0)],
                               [(0.0, 1.0), (1.0, 1.0), (2.0, 2.0)], [(0.0, 3.0), (3.0, 1.0)]))
                ix = [pk] + [max(0, pk - r.choice((1, 2, 3))) for _ in rh[1:-1]] + [r.choice((0, 1, 2))]
                ev = [(t, d, i_, 60 - k * 6) for k, ((t, d), i_) in enumerate(zip(rh, ix))]
        else:  # Avant Garde
            n = r.choice((4, 5, 6))
            ts = sorted(r.sample([x * 0.25 for x in range(0, 15)], n))
            for k, t in enumerate(ts):
                nxt = ts[k + 1] if k + 1 < len(ts) else 4.0
                ev.append((t, min(2.0, max(0.5, nxt - t)), r.choice((0, 2, 4, 6)), vv(38, 54)))
        ev.sort()
        for k, (t, d, i_, v_) in enumerate(ev):     # a note must stop before the same note is played again
            for t2, _d2, i2, _v2 in ev[k + 1:]:
                if i2 == i_ and t2 > t:
                    d = min(d, max(0.25, t2 - t - 0.05))
                    break
            ev[k] = (t, d, i_, v_)
        bars.append(ev)
    return bars


def motion_bar(st, bi, bpb):
    """Events of the chosen motion for bar number bi, scaled to the bar length."""
    no = int(st.motion_no) if str(st.motion_no).isdigit() else 1
    bars = _motion_two_bars(st.motion_feel, max(1, min(10, no)))
    f = bpb / 4.0
    out = []
    for t, d, ix, v in bars[bi % 2]:
        t *= f
        if t < bpb - 0.01:
            out.append((t, min(d * f, bpb - t + 0.5), ix, v))
    return out


def _motion_melody(st, degrees, rng, bpb, base, add):
    mel = SCALES[st.scale]
    for bi, deg in enumerate(degrees):
        dm = nearest_degree(mel, deg.root)
        if bi == len(degrees) - 1:
            p = scale_pitch(mel, dm, base)
            while p > base + 12:
                p -= 12
            add(bi * bpb, max(1.0, bpb * 0.9), p, 56)
            continue
        for t, d, ix, v in motion_bar(st, bi, bpb):
            p = scale_pitch(mel, dm + _CT[min(ix, len(_CT) - 1)], base)
            while p > base + 14:
                p -= 12
            add(bi * bpb + t, d * 0.95, p, v)


def _trim_same_pitch(notes):
    """A note stops just before the same note is played again (no stacked duplicates)."""
    by = {}
    for n in notes:
        by.setdefault(n.pitch, []).append(n)
    for ns in by.values():
        ns.sort(key=lambda x: x.start)
        for a, b in zip(ns, ns[1:]):
            if b.start < a.start + a.dur - 0.02:
                a.dur = max(0.1, b.start - a.start - 0.03)
    return notes


BASS_STYLES = ["Off (generator)", "Heartbeat", "Root hold", "Root + Fifth", "Pulse", "Gentle walk", "Lofi bounce",
               "Lullaby", "Ambient drone", "Approach note"]


def bass_bar(st, bi, degrees, base, bpb):
    """Relaxing bass patterns. Returns [(beat, length, pitch, velocity)] for bar bi."""
    deg = degrees[bi]
    nxt = degrees[(bi + 1) % len(degrees)]
    root = base + bass_of(deg)
    fifth = base + (deg.root + (6 if deg.q in ("dim", "m7b5", "dim7") else 7)) % 12
    if deg.bass >= 0 and deg.bass != deg.root:
        fifth = base + deg.root
    while fifth <= root:
        fifth += 12
    f = bpb / 4.0
    st_ = st.bass_style
    if st_ == "Heartbeat":          # root on beat 1, the same note an octave up on beat 3
        return [(0.0, 2 * f * 0.97, root, 66), (2 * f, 2 * f * 0.95, root + 12, 50)]
    if st_ == "Root hold":
        return [(0.0, bpb * 0.97, root, 64)]
    if st_ == "Root + Fifth":
        return [(0.0, 2 * f * 0.97, root, 66), (2 * f, 2 * f * 0.95, fifth, 54)]
    if st_ == "Pulse":
        return [(0.0, 2 * f * 0.97, root, 64), (2 * f, 2 * f * 0.95, root, 50)]
    if st_ == "Gentle walk":
        pitches = (root, fifth, root + 12, fifth)
        vels = (62, 50, 52, 48)
        return [(k * f, f * 0.95, pitches[k], vels[k]) for k in range(min(4, bpb))]
    if st_ == "Lofi bounce":
        return [(0.0, 1.5 * f, root, 66), (2.5 * f, 0.5 * f, root + 12, 48), (3.0 * f, f * 0.95, fifth, 50)]
    if st_ == "Lullaby":
        return [(0.0, 2.5 * f * 0.97, root, 64), (2.5 * f, 1.5 * f * 0.95, root + 12, 46)]
    if st_ == "Ambient drone":      # one long note, only re-played when the bass note changes
        if bi > 0 and bass_of(degrees[bi - 1]) == bass_of(deg):
            return []
        n = 1
        while bi + n < len(degrees) and bass_of(degrees[bi + n]) == bass_of(deg):
            n += 1
        return [(0.0, n * bpb * 0.98, root, 56)]
    if st_ == "Approach note":      # hold the root, then a soft step into the next bass note
        out = [(0.0, (bpb - f) * 0.97, root, 64)]
        if bass_of(nxt) != bass_of(deg):
            out.append((bpb - f, f * 0.9, base + bass_of(nxt) - 1, 44))
        else:
            out = [(0.0, bpb * 0.97, root, 64)]
        return out
    return [(0.0, bpb * 0.97, root, 64)]


def _gen_track_raw(st, cfg, degrees, rng, bpb, npb, final=False):
    bars = len(degrees)
    total = bars * bpb
    slots = bpb * npb
    step = 1.0 / npb
    cx = st.complexity
    pop = st.population
    base = 12 * (cfg.octave + 1) + st.key
    swing_on = npb in (2, 4)
    notes = []

    def tm(bar, slot):
        t = bar * bpb + slot * step
        if swing_on and slot % 2 == 1:
            t += st.swing * step * 0.66
        return t

    def beat_t(bar, beat):
        t = bar * bpb + beat
        if abs((beat % 1.0) - 0.5) < 1e-6:
            t += st.swing * 0.33
        return t

    def add(start, dur, pitch, vel, tight=False):
        h = st.humanize * (0.4 if tight else 1.0)
        s = max(0.0, start + rng.uniform(-1, 1) * 0.025 * h)
        d = min(dur, total - s)
        if d <= 0.02 or not 0 <= pitch <= 127:
            return
        v = max(1, min(127, int(vel + rng.uniform(-1, 1) * 10 * h)))
        notes.append(Note(s, d, int(pitch), v))

    def pick_slots(k, p0=0.8):
        s = set()
        if rng.random() < p0:
            s.add(0)
        k = max(1, min(k, slots))
        while len(s) < k:
            s.add(rng.randrange(slots))
        return sorted(s)

    def fold(p, lo=-5, hi=24):
        while p > base + hi:
            p -= 12
        while p < base + lo:
            p += 12
        return p

    prev = [None]

    def led_voicing(chord, triad_only=False):
        """Pick the inversion closest to the previous chord (smooth voice leading),
        with a little randomness so repeated sections are not identical."""
        n = 3 if triad_only else len(QUALITIES[chord.q])
        ref = prev[0] if prev[0] is not None else base + 8
        cands = []
        for inv in range(n):
            v = voicing(st, chord, base, triad_only, inv)
            cands.append((abs(sum(v) / float(len(v)) - ref), inv, v))
        cands.sort()
        pick = cands[0] if (len(cands) == 1 or rng.random() < 0.65) else cands[1]
        prev[0] = sum(pick[2]) / float(len(pick[2]))
        return pick[2]

    mode = cfg.mode

    if mode == "Melody":
        mel = SCALES[st.scale]
        strong = max(1, npb * 2)
        steps = [-1, 1]
        if cx > 0.25:
            steps += [-2, 2]
        if cx > 0.6:
            steps += [-3, 3, -4, 4]
        motif = []
        for mb in range(2):
            k = int(round(slots * (0.06 + 0.40 * pop) + rng.uniform(-1, 1)))
            sl = pick_slots(max(1, min(slots, k)))
            off = rng.choice([0, 2, 4])
            for i, s in enumerate(sl):
                nxt = sl[i + 1] if i + 1 < len(sl) else slots
                dur = min(nxt - s, npb * 3)
                if s % strong == 0:
                    off = rng.choice([0, 2, 4])
                else:
                    off = max(-3, min(7, off + rng.choice(steps)))
                motif.append((mb, s, dur, off))
        mut = 0.1 + 0.4 * cx
        for bi, deg in enumerate(degrees):
            dmap = nearest_degree(mel, deg.root)
            if bi == bars - 1:
                add(bi * bpb, max(1.0, bpb * 0.9), fold(scale_pitch(mel, dmap, base), -3), 60)
                continue
            for mb, s, dur, off in motif:
                if mb != bi % 2:
                    continue
                o = off
                if s % strong != 0 and rng.random() < mut:
                    o += rng.choice([-1, 1])
                p = fold(scale_pitch(mel, dmap + o, base), -3)
                add(tm(bi, s), dur * step * 0.95, p, 62 + rng.randrange(0, 14))

    elif mode == "Tune":
        # A song-like tune: a 2-bar motif, answered and varied in 4-bar phrases, with a breath at the end.
        if st.riff != "Off":
            _riff_melody(st.riff, st, degrees, rng, bpb, base, add)
        elif st.melody_style not in _OFFS:
            _melody_style(st.melody_style, st, degrees, rng, bpb, base, add)
        else:
            mel = SCALES[st.scale]
            mrng = random.Random(st.motif_seed * 7919 + 13) if st.motif_seed else random.Random(rng.random())
            f = bpb / 4.0
            cells = [[(0, 3.0), (3, 1.0)], [(0, 1.5), (1.5, 1.5), (3, 1.0)], [(0.5, 1.0), (1.5, 1.0), (2.5, 1.5)],
                     [(0, 2.0), (2, 2.0)], [(1, 1.5), (2.5, 1.5)], [(0, 1.0), (1, 1.0), (2, 2.0)],
                     [(0, 1.5), (2, 2.0)], [(0, 1.0), (1.5, 0.5), (2, 2.0)]]
            cells = [[(a * f, d * f) for a, d in c] for c in cells]

            def make_bar(prev):
                cell = mrng.choice(cells)
                offs, o = [], prev
                for i in range(len(cell)):
                    if o is None:
                        o = mrng.choice([0, 2, 4])
                    else:
                        o = max(-3, min(7, o + mrng.choice([-1, 1, -1, 1, 2, -2])))
                    offs.append(o)
                return cell, offs

            cell_a, off_a = make_bar(None)
            cell_b, off_b = make_bar(off_a[-1])
            off_b[-1] = min((0, 2, 4, 7), key=lambda c: abs(c - off_b[-1]))
            rise = mrng.choice([1, 2])

            def tune_fold(p):
                return fold(p, -2, 12)

            for bi, deg in enumerate(degrees):
                dmap = nearest_degree(mel, deg.root)
                pos, phrase = bi % 4, bi // 4

                def put(cell, offs, shift=0, vel=60):
                    for (s0, d0), o in zip(cell, offs):
                        if s0 >= bpb - 0.01:
                            continue
                        p = tune_fold(scale_pitch(mel, dmap + o + shift, base))
                        add(bi * bpb + s0, min(d0, bpb - s0) * 0.95, p, vel + rng.randrange(0, 8))

                if bi == bars - 1:
                    add(bi * bpb, max(1.0, bpb * 0.9), tune_fold(scale_pitch(mel, dmap, base)), 58)
                elif pos == 0:
                    put(cell_a, off_a)
                elif pos == 1:
                    put(cell_b, off_b)
                elif pos == 2:
                    put(cell_a, off_a, shift=1 if phrase % 2 == 0 else rise + 1)
                else:
                    tgt = 0 if phrase % 2 == 1 else 2
                    add(bi * bpb, bpb * 0.8, tune_fold(scale_pitch(mel, dmap + tgt, base)), 56)

    elif mode == "Arp":
        kind = rng.choice(["up", "updown", "walk"])
        p_play = 0.55 + 0.45 * pop
        idx = 0
        for bi, deg in enumerate(degrees):
            ch = voicing(st, deg, base)
            tones = ch + [ch[0] + 12]
            L = len(tones)
            seq = list(range(L)) + list(range(L - 2, 0, -1))
            if st.arp_style not in _OFFS:
                for i, ix in enumerate(arp_pattern(st.arp_style, L, bpb, npb)):
                    if ix is not None:
                        add(tm(bi, i), step * (1.6 + cx) if st.arp_style != "Heartbeat" else bpb / 2.0 * 0.95,
                            tones[ix], 62 if i % npb == 0 else 52)
                continue
            for i in range(slots):
                if kind == "up":
                    idx = i % L
                elif kind == "updown":
                    idx = seq[i % len(seq)]
                else:
                    idx = max(0, min(L - 1, idx + rng.choice([-1, 1, 1, 2, -2])))
                if i == 0 or rng.random() < p_play:
                    add(tm(bi, i), step * (1.6 + cx), tones[idx], 62 if i % npb == 0 else 52)

    elif mode == "Chord":
        for bi, deg in enumerate(degrees):
            ch = led_voicing(deg)
            hits = [0]
            if bpb >= 3 and rng.random() < min(0.85, pop * 1.3):
                hits.append(rng.choice([slots // 2, max(1, slots - npb)]))
                hits = sorted(set(hits))
            for hi_, h in enumerate(hits):
                end = hits[hi_ + 1] if hi_ + 1 < len(hits) else slots
                dur = (end - h) * step * 0.97
                for j, nn in enumerate(ch + [base + bass_of(deg) - 12]):
                    add(tm(bi, h) + j * 0.05, dur, nn, 56)

    elif mode == "Motion":
        if st.motion_feel != "Off":
            for bi, deg in enumerate(degrees):
                ch = voicing(st, deg, base)
                tones = ch + [ch[0] + 12]
                L = len(tones)
                for t_, d_, ix_, v_ in motion_bar(st, bi, bpb):
                    add(bi * bpb + t_, d_, min(104, tones[ix_ % L] + 12 * (ix_ // L)), v_)

    elif mode == "Flow":
        # soft held chord underneath + an evenly spaced arpeggio on top (like a pedalled piano ostinato)
        fp = st.flow or DEFAULT_FLOW
        beat_s = 60.0 / st.bpm
        pulse = 0.25 if fp.get("gap", 0.45) < 0.30 else 0.5
        mult = max(0.5, min(1.4, 0.5 + pop * 1.25))
        ostinati = [[0, 2, 3, 2, 1, 2, 3, 4], [0, 2, 1, 3, 2, 4, 3, 2], [1, 2, 3, 2, 4, 3, 2, 1],
                    [0, 1, 2, 1, 3, 2, 1, 2], [0, 2, 4, 3, 2, 3, 1, 2]]
        runs = [[0, 1, 2, 3, 4, 5, 6], [0, 2, 3, 4, 5, 6, 7], [0, 1, 2, 3, 4, 5, 6, 7, 8]]
        sparse = [[3, None, 2, 4, None, None, 2, None], [2, None, None, 3, None, 4, None, None],
                  [0, None, 2, None, 3, None, None, None]]
        state = {}
        main = ostinati[rng.randrange(len(ostinati))]
        alt = ostinati[rng.randrange(len(ostinati))]
        for bi, deg in enumerate(degrees):
            nxt = degrees[(bi + 1) % len(degrees)]
            ivs = list(QUALITIES[deg.q])
            tones = set((st.key + deg.root + i) % 12 for i in ivs)
            nxt_tones = set((st.key + nxt.root + i) % 12 for i in QUALITIES[nxt.q])
            t0 = bi * bpb
            end = t0 + bpb
            rp = (st.key + deg.root) % 12
            low = 30 + ((st.key + bass_of(deg)) % 12 - 30) % 12
            # held chord (soft): bass root, root, then upper tones
            padp = [low, low + 12]
            for i_ in ivs[1:]:
                padp.append(48 + ((st.key + deg.root + i_) - 48) % 12)
            for j, pp in enumerate(padp):
                add(t0 + j * 0.02, bpb * 0.99, pp, 46 if j else 52, True)
            # arpeggio ladder of chord tones, rising from the root around C3-B3
            r0 = 60 + (rp - 60) % 12
            ladder = []
            o = 0
            while len(ladder) < 12:
                for i_ in ivs:
                    ladder.append(r0 + i_ + 12 * o if i_ < 12 else r0 + i_ + 12 * o)
                o += 1
            ladder = [p for p in ladder if p <= max(fp["hi"], 84) + 2][:10]
            tpls = fp.get("tpl")
            if tpls and st.flow_style in _OFFS and rng.random() < st.style_strength:
                prev_n = state.get("n", 4)
                cands = [rng.randrange(len(tpls)) for _ in range(4)]
                cands = [c for c in cands if c != state.get("i")] or cands
                ci = min(cands, key=lambda c: abs(len(tpls[c]) * mult - prev_n))
                state["i"] = ci
                tp = [e for e in tpls[ci] if e[0] < bpb - 0.2]
                if mult < 0.95:
                    tp = [e for k_, e in enumerate(tp) if k_ == 0 or rng.random() < mult]
                state["n"] = len(tp)
                for k, (o, d, rk) in enumerate(tp):
                    p = ladder[min(rk, len(ladder) - 1)]
                    t = t0 + o
                    room = end - t + (2.0 if (p % 12) in nxt_tones else 0.0)
                    vel = int(50 + (5 if k == 0 else 0) - (3 if p >= 72 else 0) + rng.uniform(-1, 1) * fp["spread"])
                    add(t, max(0.3, min(d * 1.1, room)), p, max(30, vel))
                continue
            kind = rng.random()
            if bi == 0 or kind < 0.14 + 0.2 * (fp.get("up", 0.58) - 0.5):
                pat = runs[rng.randrange(len(runs))]
            elif kind < 0.30:
                pat = sparse[rng.randrange(len(sparse))]
            else:
                pat = main if rng.random() < 0.75 else alt
            keep_n = max(4, int(round(len(pat) * mult * rng.uniform(0.85, 1.0))))
            start = rng.choice((0.0, 0.0, pulse))
            if st.flow_style not in _OFFS:
                pat = FLOW_PATTERNS[st.flow_style]
                keep_n, start = len(pat), 0.0
            hold = fp["mid_dur"] / beat_s
            for k, idx in enumerate(pat[:keep_n]):
                if idx is None or idx >= len(ladder):
                    continue
                t = t0 + start + k * pulse
                if t >= end - 0.2:
                    break
                p = ladder[idx]
                dur = max(pulse * 1.5, (end - t) * rng.uniform(0.55, 1.0), hold * rng.uniform(0.4, 0.9))
                room = end - t + (2.0 if (p % 12) in nxt_tones else 0.0)
                vel = int(50 + (5 if k == 0 else 0) - (3 if p >= 72 else 0) + rng.uniform(-1, 1) * fp["spread"])
                add(t, min(dur, room), p, max(30, vel))

    elif mode == "Ballad":
        # slow ballad hands: low root in the left hand, a rolled chord on top, pedal-style long notes
        for bi, deg in enumerate(degrees):
            rh = led_voicing(deg, False)
            root = base + bass_of(deg) - 12
            while root < base - 26:
                root += 12
            add(bi * bpb, bpb * 0.98, root, 54, True)
            if rng.random() < 0.25 + 0.5 * pop:
                add(bi * bpb + bpb / 2.0, bpb * 0.48, root + 7, 40, True)
            for j, nn in enumerate(rh):
                add(bi * bpb + j * 0.035, bpb * 0.98 - j * 0.035, nn, 62 - 2 * j)
            if rng.random() < 0.20 + 0.45 * pop:
                for j, nn in enumerate(rh[-2:]):
                    add(bi * bpb + bpb / 2.0 + j * 0.03, bpb * 0.46, nn, 44)
            if rng.random() < 0.15 + 0.35 * cx:
                add(bi * bpb + bpb * 0.75, bpb * 0.24, rh[-1] + 12 if rh[-1] + 12 <= base + 30 else rh[-1], 40)

    elif mode == "Rhythm":
        for bi, deg in enumerate(degrees):
            ch = led_voicing(deg)
            k = int(round(1 + slots * (0.05 + 0.30 * pop) + rng.uniform(-0.5, 0.5)))
            sl = pick_slots(max(1, min(slots, k)), 1.0)
            for i, s in enumerate(sl):
                nxt = sl[i + 1] if i + 1 < len(sl) else slots
                dur = min(nxt - s, npb * 2) * step * 0.9
                for j, nn in enumerate(ch):
                    add(tm(bi, s) + j * 0.015, dur, nn, 56 + (8 if s == 0 else 0))

    elif mode == "Pad":
        for bi, deg in enumerate(degrees):
            for nn in led_voicing(deg, True):
                add(bi * bpb, bpb * 0.99, nn, 38, True)

    elif mode == "Strings":
        for bi, deg in enumerate(degrees):
            for j, nn in enumerate(led_voicing(deg, False)):
                add(bi * bpb + j * 0.04, bpb * 0.99 - j * 0.04, nn, 46, True)

    elif mode == "Bass":
        for bi, deg in enumerate(degrees):
            if st.bass_style not in _OFFS:
                for t_, d_, p_, v_ in bass_bar(st, bi, degrees, base, bpb):
                    add(bi * bpb + t_, d_, p_, v_, True)
                continue
            root = base + bass_of(deg)
            fifth = base + (deg.root + (6 if deg.q in ("dim", "m7b5", "dim7") else 7)) % 12
            if deg.bass >= 0 and deg.bass != deg.root:       # slash chord: the 'other' note is the chord root
                fifth = base + deg.root
                if fifth <= root:
                    fifth += 12
            if pop < 0.3:
                r = rng.random()
                half = bpb / 2.0
                if r < 0.55 or bpb < 4:
                    add(bi * bpb, bpb * 0.97, root, 66, True)
                elif r < 0.80:
                    add(bi * bpb, half * 0.97, root, 66, True)
                    add(bi * bpb + half, half * 0.95, fifth if rng.random() < 0.6 else root + 12, 58, True)
                else:
                    add(bi * bpb, (bpb - 1) * 0.97, root, 66, True)
                    add(bi * bpb + bpb - 1, 0.95, fifth, 56, True)
            else:
                k = int(round(1 + slots * 0.25 * pop + rng.uniform(-0.5, 0.5)))
                sl = pick_slots(max(1, min(slots, k)), 1.0)
                for i, s in enumerate(sl):
                    nxt = sl[i + 1] if i + 1 < len(sl) else slots
                    dur = min(nxt - s, npb * 2) * step * 0.95
                    p = root
                    r = rng.random()
                    if s != 0:
                        if r < 0.3 * (0.4 + cx):
                            p = fifth
                        elif r < 0.45 * (0.4 + cx):
                            p = root + 12
                    add(tm(bi, s), dur, p, 70 if s == 0 else 62, True)

    elif mode == "Drums":
        snares = [1, 3] if bpb >= 4 else [1]
        for bi in range(bars):
            b = bi * bpb
            add(b, 0.1, 36, 84, True)
            if rng.random() < 0.55:
                add(beat_t(bi, (bpb / 2.0 + 0.5) if bpb >= 4 else 1.5), 0.1, 36, 70, True)
            for sb in snares:
                add(b + sb, 0.1, 38, 62, True)
            if rng.random() < 0.05 + 0.25 * cx:
                add(b + bpb - 0.25, 0.1, 38, 34, True)
            for s in range(slots):
                if rng.random() < 0.4 + 0.55 * pop:
                    add(tm(bi, s), 0.1, 42, 48 if s % npb == 0 else 36, True)
            if rng.random() < 0.25:
                add(beat_t(bi, bpb - 0.5), 0.3, 46, 40, True)

    if final and bars > 0:
        fs = (bars - 1) * bpb
        notes = [n for n in notes if n.start < fs - 1e-6]
        for n in notes:
            n.dur = min(n.dur, fs - n.start)
        ch = degrees[-1]
        if mode == "Drums":
            notes.append(Note(fs, 1.0, 36, 72))
        elif mode == "Melody":
            notes.append(Note(fs, bpb * 0.98, base + 12 + ch.root, 74))
        elif mode == "Bass":
            notes.append(Note(fs, bpb * 0.98, base + bass_of(ch), 78))
        else:
            if mode in ("Ballad", "Flow"):
                notes.append(Note(fs, bpb * 0.98, base + bass_of(ch) - 12, 66))
            vel = {"Pad": 56, "Strings": 62}.get(mode, 68)
            for j, nn in enumerate(led_voicing(ch, False)):
                notes.append(Note(fs + (0.03 * j if mode in ("Arp", "Chord", "Rhythm") else 0.0),
                                  bpb * 0.98, int(nn), vel))
    return notes


def generate_section(st, tracks, seed, chords=None, var=0, final=False):
    custom = chords is not None
    if chords is None:
        chords = gen_chords(st, random.Random(seed * 1009 + 5), st.bars)
    sec = Section(bars=len(chords), bpb=st.bpb, npb=st.npb, chords=list(chords), seed=seed,
                  custom=custom, var=var, final=final)
    regen_all(sec, st, tracks)
    return sec


def regen_all(sec, st, tracks):
    sec.notes = [gen_track(st, cfg, sec.chords, _track_rng(sec.seed, i, cfg, sec.var), sec.bpb, sec.npb,
                          sec.final)
                 for i, cfg in enumerate(tracks)]


def regen_track(sec, st, tracks, i):
    cfg = tracks[i]
    cfg.regen += 1
    sec.notes[i] = gen_track(st, cfg, sec.chords, _track_rng(sec.seed, i, cfg, sec.var), sec.bpb, sec.npb,
                             sec.final)


def set_chords(sec, st, tracks, chords):
    """Use hand-picked / typed chords (one per bar). They follow the Key setting."""
    sec.chords = list(chords)
    sec.custom = True
    regen_all(sec, st, tracks)


def regenerate(sec, st, tracks):
    """Rebuild a section after a setting changed. Hand-picked chords are kept
    (and transpose with the Key); generated chords are rebuilt from the seed."""
    chords = None
    if sec.custom:
        chords = [sec.chords[i % len(sec.chords)] for i in range(st.bars)]
    new = generate_section(st, tracks, sec.seed, chords, sec.var)
    return new


def vary(sec, st, tracks):
    """Keep chords, bass, pad and drums; give every melody-type track new ideas (like pressing New on each)."""
    for i, cfg in enumerate(tracks):
        if cfg.mode in ("Melody", "Tune", "Flow", "Ballad", "Arp", "Rhythm"):
            regen_track(sec, st, tracks, i)


# ---- full-length arrangement (Spotify single / YouTube long video) -----------------------

_PATTERN = ["A", "A2", "B", "A2", "A", "B2"]
PART_NAMES = {"Intro": "Intro", "Outro": "Outro", "A": "Theme", "A2": "Theme (new melody)",
              "B": "Contrast", "B2": "Contrast (new melody)"}


def _ramp(sec, f0, f1):
    """Fade velocities linearly across a section (a soft fade in / out)."""
    total = float(sec.total_beats)
    keep = total - sec.bpb if sec.final else total + 1   # the held last chord keeps its velocity
    for ns in sec.notes:
        for n in ns:
            if n.start >= keep - 1e-6:
                continue
            f = f0 + (f1 - f0) * min(1.0, max(0.0, n.start / total))
            n.vel = max(1, min(127, int(n.vel * f)))


ARC_MODES = ("Flow", "Melody", "Arp", "Rhythm", "Ballad", "Chord", "Motion")


def _smooth(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def arc_density(p):
    """Whole-track shape: sparse start, fuller toward ~65 %, then thinning for the ending."""
    if p <= 0.65:
        return 0.45 + 0.55 * _smooth(p / 0.65)
    return 1.0 - 0.5 * _smooth((p - 0.65) / 0.35)


def _arc(sec, tracks, start_beat, total_beats, dens=None):
    """Thin the busy tracks bar by bar following arc_density. Held chords always stay;
    at low density only beats 1 and 3 remain, at medium density only the on-beats."""
    bpb = sec.bpb
    for i, cfg in enumerate(tracks):
        if cfg.mode not in ARC_MODES or not sec.notes[i]:
            continue
        out = []
        for n in sec.notes[i]:
            if n.dur >= bpb * 0.8:
                out.append(n)
                continue
            bar = int(n.start // bpb)
            d = dens(bar) if dens else arc_density((start_beat + bar * bpb) / float(total_beats))
            pos = n.start - bar * bpb
            on_beat = abs(pos - round(pos)) < 0.06
            half = abs(pos / 2.0 - round(pos / 2.0)) < 0.03
            if d >= 0.8 or (d >= 0.55 and on_beat) or (d < 0.55 and half):
                out.append(n)
        if out:
            sec.notes[i] = out


def _thin(sec, st, tracks, drop_modes):
    """Empty the tracks whose mode is in drop_modes, but never leave the section silent."""
    ok = audible(tracks)
    kept = []
    for i, cfg in enumerate(tracks):
        if cfg.mode in drop_modes:
            sec.notes[i] = []
        elif ok[i] and sec.notes[i]:
            kept.append(i)
    if not kept:   # e.g. a lofi preset with only bass left: bring the melody back
        for i, cfg in enumerate(tracks):
            if ok[i] and cfg.mode in ("Melody", "Arp"):
                sec.notes[i] = gen_track(st, cfg, sec.chords, _track_rng(sec.seed, i, cfg, sec.var),
                                         sec.bpb, sec.npb, sec.final)



_EXT_MAJOR = ["", "add9", "6", "maj7"]
_EXT_MINOR = ["m", "m7", "madd9"]


def vary_chords(chords, rng):
    """Same harmony, fresher colour: swap in extensions, and sometimes lead back with the
    dominant (V) at the end of a 4-bar phrase."""
    out = []
    for c in chords:
        q = c.q
        if rng.random() < 0.45:
            if q == "":
                q = rng.choice(_EXT_MAJOR)
            elif q == "m":
                q = rng.choice(_EXT_MINOR)
        out.append(Chord(c.root, q))
    for i in range(3, len(out) - 1, 4):
        if rng.random() < 0.35:
            out[i] = Chord(7, "")
    return out


# ---- "Story" structure: sections with jobs, sized in whole 4-bar phrases --------------------
# (label, kind, weight) - weights follow the research plans for 3 / 5 / 7 / 10 minutes
STORY_PLANS = {
    3: [("Intro", "Intro", 5), ("Main A", "A", 8), ("Development A", "Dev", 8), ("Main B", "B", 8),
        ("Emotional peak", "Peak", 8), ("Breakdown", "Break", 5), ("Outro", "Outro", 5)],
    5: [("Intro", "Intro", 8), ("Main A", "A", 10), ("Development A", "Dev", 10), ("Main B", "B", 10),
        ("Emotional peak", "Peak", 13), ("Breakdown", "Break", 10), ("Main A reprise", "Reprise", 10),
        ("Outro", "Outro", 4)],
    7: [("Intro", "Intro", 10), ("Main A", "A", 10), ("Development A", "Dev", 10), ("Main B", "B", 10),
        ("Emotional build", "Peak", 13), ("Main C", "C", 13), ("Breakdown", "Break", 13),
        ("Main A reprise", "Reprise", 15), ("Outro", "Outro", 11)],
    10: [("Intro", "Intro", 10), ("Main A", "A", 13), ("Development A", "Dev", 11), ("Main B", "B", 11),
         ("Development B", "Dev", 11), ("Emotional peak", "Peak", 11), ("Breakdown", "Break", 11),
         ("Main C", "C", 11), ("Development C", "Dev", 13), ("Emotional release", "Release", 12),
         ("Main A reprise", "Reprise", 17), ("Outro", "Outro", 18)],
}
STORY_DROP = {   # instrument roles that rest in each part
    "Intro": ("Melody", "Tune", "Arp", "Rhythm", "Drums", "Chord", "Strings"),
    "A": ("Chord", "Strings", "Drums", "Rhythm"),
    "Dev": ("Drums",),
    "B": ("Drums",),
    "C": ("Drums",),
    "Peak": (),
    "Release": ("Drums", "Rhythm"),
    "Break": ("Rhythm", "Drums", "Bass", "Chord", "Strings", "Arp"),
    "Reprise": ("Strings", "Drums"),
    "Outro": ("Rhythm", "Drums"),
}
STORY_DENS = {"Intro": 0.5, "A": 0.85, "Dev": 0.9, "B": 0.9, "C": 0.9, "Peak": 1.0, "Release": 0.7,
              "Break": 0.5, "Reprise": 0.85, "Outro": 0.5}
STORY_VEL = {"Intro": (0.6, 1.0), "Peak": (1.1, 1.1), "Break": (0.85, 0.85), "Outro": (1.0, 0.8)}


def story_sizes(plan, total_bars):
    wsum = float(sum(w for _, _, w in plan))
    raw = [w / wsum * total_bars for _, _, w in plan]
    mins = [8 if k == "Outro" else 4 for _, k, _ in plan]
    bars = [max(m, 4 * int(round(r / 4.0))) for r, m in zip(raw, mins)]
    for _ in range(40):
        diff = total_bars - sum(bars)
        if diff >= 2:
            j = max(range(len(bars)), key=lambda i: raw[i] - bars[i])
            bars[j] += 4
        elif diff <= -2:
            cand = [i for i in range(len(bars)) if bars[i] - 4 >= mins[i]]
            if not cand:
                break
            j = max(cand, key=lambda i: bars[i] - raw[i])
            bars[j] -= 4
        else:
            break
    return bars


def _fade(sec, i, f0, f1, b0, b1):
    """Scale the velocities of track i linearly from f0 to f1 between beats b0 and b1."""
    keep = sec.total_beats - sec.bpb if sec.final else sec.total_beats + 1
    span = float(max(0.01, b1 - b0))
    for n in sec.notes[i]:
        if n.start < b0 - 1e-6 or n.start >= b1 - 1e-6 or n.start >= keep - 1e-6:
            continue
        f = f0 + (f1 - f0) * (n.start - b0) / span
        n.vel = max(12, min(127, int(n.vel * f)))


def _peak_lift(sec, tracks):
    """Make the emotional peak feel bigger: melody doubled an octave up, pad with an upper octave."""
    for i, cfg in enumerate(tracks):
        if not sec.notes[i]:
            continue
        if cfg.mode in ("Melody", "Flow", "Ballad", "Tune"):
            extra = [Note(n.start, n.dur, n.pitch + 12, max(1, int(n.vel * 0.72)))
                     for n in sec.notes[i] if n.pitch + 12 <= 100]
        elif cfg.mode == "Pad":
            extra = [Note(n.start, n.dur, n.pitch + 12, max(1, int(n.vel * 0.8)))
                     for n in sec.notes[i] if n.pitch + 12 <= 100 and n.dur >= sec.bpb * 0.8]
        else:
            continue
        sec.notes[i] = sec.notes[i] + extra


def _story_polish(sec, tracks, kind, prev_kind, next_kind):
    bpb = sec.bpb
    total = sec.total_beats
    for i, cfg in enumerate(tracks):
        if not sec.notes[i]:
            continue
        m = cfg.mode
        # pad / strings follow the story: soft intro, swell at the peak, fade in the outro
        if m in ("Pad", "Strings"):
            if kind == "Intro":
                _fade(sec, i, 0.5, 0.95, 0, total)
            elif kind == "Peak":
                _fade(sec, i, 1.0, 1.15, 0, total)
            elif kind == "Outro":
                _fade(sec, i, 0.95, 0.55, 0, total)
        # instruments that come back after resting enter softly over 2 bars
        if prev_kind and m in STORY_DROP[prev_kind] and m not in STORY_DROP[kind]:
            _fade(sec, i, 0.5, 1.0, 0, 2 * bpb)
        # instruments that rest in the next part fade over the last 2 bars
        if next_kind and m in STORY_DROP[next_kind] and m not in STORY_DROP[kind]:
            _fade(sec, i, 1.0, 0.5, total - 2 * bpb, total)
        # last bar before any change: the busy notes thin out (no abrupt stop)
        if next_kind and m in ("Arp", "Rhythm", "Flow", "Melody", "Ballad", "Chord"):
            keep = []
            for n in sec.notes[i]:
                if n.start >= total - bpb and n.dur < bpb * 0.8 and n.start - (total - bpb) >= bpb - 1.0 - 1e-6:
                    continue
                keep.append(n)
            sec.notes[i] = keep or sec.notes[i]


# ---- Custom plan ("Intro 8, A 16, B 16, A 16, Outro 4") and Auto chords ----------------------
_PLAN_NAMES = {
    "intro": "Intro", "a": "A", "main": "A", "maina": "A", "theme": "A", "b": "B", "mainb": "B",
    "c": "C", "mainc": "C", "dev": "Dev", "development": "Dev", "peak": "Peak", "build": "Peak",
    "break": "Break", "breakdown": "Break", "reprise": "Reprise", "release": "Release",
    "outro": "Outro", "end": "Outro", "ending": "Outro",
}
_PLAN_LABELS = {"Intro": "Intro", "A": "Main A", "B": "Main B", "C": "Main C", "Dev": "Development",
                "Peak": "Emotional peak", "Break": "Breakdown", "Reprise": "Main A reprise",
                "Release": "Emotional release", "Outro": "Outro"}


def parse_custom_plan(text):
    """'Intro 8, A 16, B 16, A 16, Outro 4' -> ([(label, kind, bars), ...], [warnings]).
    A second 'A' becomes a lighter reprise. Parts are at least 4 bars and at most 64."""
    import re
    plan, warns, seen_a, seen_other = [], [], False, False
    for tok in re.split(r"[,;\n+>]+|\s{2,}", text or ""):
        tok = tok.strip()
        if not tok:
            continue
        m = re.match(r"^([A-Za-z ]+?)\s*[:=x-]?\s*(\d+)\s*(?:bars?|b)?$", tok)
        if not m:
            warns.append("Could not read '%s' (write it like  A 16 )" % tok)
            continue
        name = re.sub(r"[^a-z]", "", m.group(1).lower())
        kind = _PLAN_NAMES.get(name)
        if kind is None:
            warns.append("Unknown part '%s' (use Intro, A, B, C, Dev, Peak, Break, Reprise, Release, Outro)"
                         % m.group(1).strip())
            continue
        bars = int(m.group(2))
        if bars < 4:
            warns.append("%s %d is too short - made it 4 bars" % (m.group(1).strip(), bars))
            bars = 4
        if bars > 64:
            warns.append("%s %d is too long - made it 64 bars" % (m.group(1).strip(), bars))
            bars = 64
        label = _PLAN_LABELS[kind]
        if kind == "A":
            if seen_a and seen_other:
                kind, label = "Reprise", "Main A (again)"
            elif seen_a:
                label = "Main A (repeat)"
            seen_a = True
        elif kind not in ("Intro", "Outro"):
            seen_other = True
        plan.append((label, kind, bars))
    return plan, warns


AUTO_FLAVOURS = ["Family", "Circle of fifths", "7th", "9th"]
# what Mixed uses for each part
_MIXED = {"Intro": "Family", "A": "Family", "Outro": "Family", "Dev": "7th", "B": "Circle of fifths",
          "C": "9th", "Peak": "9th", "Break": "7th", "Release": "9th", "Reprise": "9th"}
_CIRCLE_PROGS = [[0, 5, 1, 4], [2, 5, 1, 4], [5, 1, 4, 0], [3, 5, 1, 4]]   # steps down the circle of fifths


def _nine(c):
    if c.q in ("", "maj7", "6", "add9"):
        return Chord(c.root, "maj9", c.bass)
    if c.q in ("m", "m7", "madd9"):
        return Chord(c.root, "m9", c.bass)
    return c


def _flavour_chord(st, c, flavour):
    """Same chord degree, other colour: Family = triads, 7th = sevenths, 9th = 9ths."""
    parent = SCALES[PARENT.get(st.scale, st.scale)]
    deg = next((d for d in range(7) if scale_pitch(parent, d, 0) % 12 == c.root), None)
    if deg is None:
        return c
    if flavour == "Family":
        out = degree_chord(st, deg, False)
    elif flavour == "9th":
        out = _nine(degree_chord(st, deg, True))
    else:
        out = degree_chord(st, deg, True)
    return Chord(out.root, out.q, c.bass)


def _flavour_part(st, chords, flavour):
    return [_flavour_chord(st, c, flavour) for c in chords]


def _circle_chords(st, n, idx, flavour):
    prog = _CIRCLE_PROGS[idx % len(_CIRCLE_PROGS)]
    sev = flavour != "Family"
    out = [degree_chord(st, prog[i % len(prog)], sev) for i in range(n)]
    return [_nine(c) for c in out] if flavour == "9th" else out


def build_story(st, tracks, target_sec, home, base_seed, plan=None, user_secs=None):
    rng = random.Random(base_seed * 31 + 11)
    bar_sec = st.bpb * 60.0 / st.bpm
    custom_plan = bool(plan)
    if custom_plan:
        sizes = [b for _, _, b in plan]
        plan = [(lab, kind, b) for lab, kind, b in plan]
    else:
        total_bars = max(16, int(round(target_sec / bar_sec)))
        minutes = target_sec / 60.0
        key = 3 if minutes <= 4 else 5 if minutes <= 6 else 7 if minutes <= 8.5 else 10
        plan = STORY_PLANS[key]
        sizes = story_sizes(plan, total_bars)
    auto = st.auto_chords and (custom_plan or st.auto_full)
    user_secs = user_secs or [None] * 6
    sec_bars = len(home) if home else 8
    tonic = degree_chord(st, 0, st.sevenths)
    home_key = tuple(home[:4])
    alts = []
    for pr in (st.progs or PROGRESSIONS[st.scale]):
        cand = [degree_chord(st, pr[i % len(pr)], st.sevenths) for i in range(sec_bars)]
        cand[-1] = tonic
        if tuple(cand[:4]) != home_key and cand not in alts:
            alts.append(cand)
    rng.shuffle(alts)
    if not alts:
        alts = [gen_chords(st, rng, sec_bars)]

    def cycle(chords, n):
        return [chords[i % len(chords)] for i in range(n)]

    sections, parts, acc = [], [], 0.0
    nb = 0
    for k, ((label, kind, _w), b) in enumerate(zip(plan, sizes)):
        fl = (_MIXED.get(kind, "Family") if st.auto_mixed else st.auto_flavour) if auto else None
        if kind in ("B", "C"):
            mine = user_secs[1 if kind == "B" else 2] if (custom_plan and not auto) else None
            if mine and tuple(mine[:4]) != home_key:
                chords = cycle(list(mine), b)
            elif auto and fl == "Circle of fifths":
                chords = _circle_chords(st, b, nb + 1, fl)
            else:
                chords = cycle(alts[nb % len(alts)], b)
                if auto:
                    chords = _flavour_part(st, chords, fl)
            nb += 1
        elif kind in ("Dev", "Peak"):
            chords = vary_chords(cycle(_flavour_part(st, home, fl) if auto else home, b), rng)
            if auto and fl in ("7th", "9th"):
                chords = _flavour_part(st, chords, fl)
        else:
            chords = cycle(_flavour_part(st, home, fl) if auto else home, b)
        if kind == "Outro":
            chords[-1] = tonic
            if len(chords) > 1:
                chords[-2] = Chord(7, "")
        if kind in ("A", "Reprise"):
            seed, var = base_seed, 0                       # the main melody comes back unchanged
        else:
            seed, var = base_seed + 101 * (k + 1), k
        wave = 0.9 + 0.2 * (0.5 + 0.5 * math.sin(2 * math.pi * k / 7.0))
        stk = replace(st, population=max(0.05, min(1.0, st.population * wave)),
                      motif_seed=base_seed + (7 if kind in ("B", "C") else 0))
        sec = generate_section(stk, tracks, seed, chords, var=var, final=(kind == "Outro"))
        _thin(sec, stk, tracks, STORY_DROP[kind])
        if kind in STORY_VEL:
            f0, f1 = STORY_VEL[kind]
            _ramp(sec, f0, f1)
        d0 = STORY_DENS[kind]
        _arc(sec, tracks, 0, 1, dens=lambda bar, d0=d0: d0)
        if kind == "Peak":
            _peak_lift(sec, tracks)
        _story_polish(sec, tracks, kind, plan[k - 1][1] if k > 0 else None,
                      plan[k + 1][1] if k + 1 < len(plan) else None)
        sec.label, sec.kind = label, kind
        sections.append(sec)
        span = b * bar_sec
        parts.append((label, kind, b, acc, acc + span))
        acc += span
    return sections, parts


def build_arrangement(st, tracks, target_sec, home, base_seed, story=False, plan=None, user_secs=None):
    if plan:
        return build_story(st, tracks, target_sec, home, base_seed, plan=plan, user_secs=user_secs)
    if story and target_sec <= 12 * 60:
        return build_story(st, tracks, target_sec, home, base_seed)
    """Turn one idea into a full track of about target_sec seconds:
    Intro -> Theme / Contrast sections -> Outro.  The Theme is your chords; Contrast parts
    rotate through other progressions; repeats get new chord colours, new voicings and
    new bass / chord rhythms so nothing loops identically.
    Returns (sections, parts); parts = [(label, kind, bars, start_sec, end_sec)]."""
    rng = random.Random(base_seed * 31 + 7)
    bar_sec = st.bpb * 60.0 / st.bpm
    total_bars = max(12, int(round(target_sec / bar_sec)))
    sec_bars = st.bars if st.bars >= 4 else 8
    sizes, rem = [], total_bars
    while rem >= 4:
        b = min(sec_bars, rem)
        sizes.append(b)
        rem -= b
    while len(sizes) < 3:
        sizes.append(sec_bars)

    def cycle(chords, n):
        return [chords[i % len(chords)] for i in range(n)]

    # other progressions for the Contrast parts (never the same as the Theme)
    home_key = tuple(cycle(home, sec_bars)[:4])
    tonic = degree_chord(st, 0, st.sevenths)
    alts = []
    for pr in (st.progs or PROGRESSIONS[st.scale]):
        cand = [degree_chord(st, pr[i % len(pr)], st.sevenths) for i in range(sec_bars)]
        cand[-1] = tonic
        if tuple(cand[:4]) != home_key and cand not in alts:
            alts.append(cand)
    rng.shuffle(alts)
    if not alts:
        alts = [gen_chords(st, rng, sec_bars)]

    sections, parts, acc = [], [], 0.0
    seen = {}
    n = len(sizes)
    for k, b in enumerate(sizes):
        if k == 0:
            kind = "Intro"
        elif k == n - 1:
            kind = "Outro"
        else:
            kind = _PATTERN[(k - 1) % len(_PATTERN)]
        m = seen.get(kind, 0)
        seen[kind] = m + 1
        if kind in ("B", "B2"):
            bi = seen.get("B", 0) + seen.get("B2", 0) - 1
            chords = cycle(alts[bi % len(alts)], b)
        else:
            chords = cycle(home, b)
        if kind in ("A2", "B2"):
            chords = vary_chords(chords, rng)
        if kind == "Outro":
            chords[-1] = tonic                               # come home on the tonic
            if len(chords) > 1:
                chords[-2] = Chord(7, "")                    # V -> I cadence
        if kind in ("A", "B"):
            seed = base_seed + (0 if m % 3 == 0 else 13 * m) + (7 if kind == "B" else 0)
        else:
            seed = base_seed + 101 * (k + 1)
        wave = 0.8 + 0.4 * (0.5 + 0.5 * math.sin(2 * math.pi * k / 10.0))
        stk = replace(st, population=max(0.05, min(1.0, st.population * wave)))
        sec = generate_section(stk, tracks, seed, chords, var=k, final=(kind == "Outro"))
        if kind == "Intro":
            _thin(sec, stk, tracks, ("Melody", "Arp", "Rhythm", "Drums"))
            _ramp(sec, 0.5, 1.0)
        elif kind == "Outro":
            _thin(sec, stk, tracks, ("Rhythm", "Drums"))
            _ramp(sec, 1.0, 0.8)
        _arc(sec, tracks, sum(x.total_beats for x in sections), sum(sizes) * st.bpb)
        sec.label = PART_NAMES[kind]
        sections.append(sec)
        span = b * bar_sec
        parts.append((PART_NAMES[kind], kind, b, acc, acc + span))
        acc += span
    return sections, parts


# ---- MIDI file ---------------------------------------------------------------------------

def _vlq(n):
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


def _meta(kind, data):
    return bytes([0xFF, kind]) + _vlq(len(data)) + data


def _chunk(events, end_tick):
    events.sort(key=lambda e: (e[0], e[1]))
    data = bytearray()
    last = 0
    for tick, _, b in events:
        data += _vlq(tick - last) + b
        last = tick
    data += _vlq(max(0, end_tick - last)) + b"\xFF\x2F\x00"
    return b"MTrk" + struct.pack(">I", len(data)) + bytes(data)


PEDAL_MODES = ("Flow", "Tune", "Melody", "Ballad", "Arp", "Chord", "Rhythm", "Motion")
EXPR_LEVELS = {"Intro": (70, 100), "A": (100, 100), "Dev": (100, 108), "B": (104, 108), "C": (104, 108),
               "Peak": (108, 127), "Release": (112, 96), "Break": (96, 88), "Reprise": (96, 102),
               "Outro": (100, 55)}


def cc_events(sections, st, cfg):
    """Control-change events for one track: [(beat, controller, value)].
    Sustain pedal (CC64) re-pressed on every chord change for piano tracks, and expression
    (CC11) swells for pad / strings that follow the story of a full track."""
    ev = []
    total = float(sum(s.total_beats for s in sections))
    if st.pedal and cfg.mode in PEDAL_MODES and cfg.program <= 7 and total > 0:
        offset, prev = 0.0, None
        down_at = None
        for sec in sections:
            for bar, ch in enumerate(sec.chords):
                t = offset + bar * sec.bpb
                key = (ch.root, ch.q, ch.bass)
                if prev is None:
                    ev.append((0.0, 64, 127))
                    down_at = t
                elif key != prev or t - down_at >= 2 * sec.bpb - 1e-6:
                    ev.append((max(0.0, t - 0.04), 64, 0))
                    ev.append((t + 0.06, 64, 127))
                    down_at = t
                prev = key
            offset += sec.total_beats
        ev.append((total, 64, 0))
    if st.expr and cfg.mode in ("Pad", "Strings") and len(sections) > 1:
        offset = 0.0
        for sec in sections:
            lv = EXPR_LEVELS.get(sec.kind)
            n = max(1, int(sec.total_beats))
            for k in range(n + 1 if sec is sections[-1] else n):
                f = k / float(n)
                if lv:
                    v = lv[0] + (lv[1] - lv[0]) * f
                else:
                    v = 58 + 69 * arc_density((offset + f * sec.total_beats) / total)
                ev.append((offset + k, 11, int(max(1, min(127, v)))))
            offset += sec.total_beats
    return ev


def to_midi(sections, st, tracks, master=100, only=None) -> bytes:
    total_beats = sum(s.total_beats for s in sections)
    end_tick = int(total_beats * PPQ)
    tempo = int(60_000_000 / st.bpm)
    head = [
        (0, 0, _meta(0x03, b"CalmComposer")),
        (0, 0, _meta(0x51, tempo.to_bytes(3, "big"))),
        (0, 0, _meta(0x58, bytes([sections[0].bpb, 2, 24, 8]))),
    ]
    off = 0.0
    for sec in sections:        # part names show up as markers / locators in a DAW
        if sec.label:
            head.append((int(round(off * PPQ)), 0, _meta(0x06, sec.label.encode("latin-1", "replace"))))
        off += sec.total_beats
    chunks = [_chunk(head, end_tick)]
    ok = audible(tracks)
    for i, cfg in enumerate(tracks):
        if not ok[i] or (only is not None and i != only):
            continue
        ch = channel_of(i, cfg)
        ev = [(0, 0, _meta(0x03, ("Track %d %s" % (i + 1, cfg.mode)).encode()))]
        if cfg.mode != "Drums":
            ev.append((0, -1, bytes([0xC0 | ch, cfg.program])))
        ev.append((0, -1, bytes([0xB0 | ch, 10, max(0, min(127, cfg.pan))])))
        ev.append((0, -1, bytes([0xB0 | ch, 7, max(0, min(127, master))])))
        for beat, cc, val in cc_events(sections, st, cfg):
            ev.append((int(round(beat * PPQ)), -1 if val else 0, bytes([0xB0 | ch, cc, val])))
        count = 0
        offset = 0.0
        for sec in sections:
            for n in sec.notes[i]:
                on = int(round((offset + n.start) * PPQ))
                off = on + max(1, int(round(n.dur * PPQ)))
                v = eff_vel(n.vel, cfg)
                ev.append((on, 1, bytes([0x90 | ch, n.pitch, v])))
                ev.append((off, 0, bytes([0x80 | ch, n.pitch, 0])))
                count += 1
            offset += sec.total_beats
        if count:
            chunks.append(_chunk(ev, end_tick))
    header = b"MThd" + struct.pack(">IHHH", 6, 1, len(chunks), PPQ)
    return header + b"".join(chunks)


def to_messages(sections, st, tracks, master=100):
    """Time-sorted (sec, order, status, d1, d2, track_index) for live playback.
    Velocities are raw; the player applies volume / mute live."""
    spb = 60.0 / st.bpm
    msgs = []
    offset = 0.0
    for i, cfg in enumerate(tracks):
        ch = channel_of(i, cfg)
        msgs.append((0.0, -1, 0xB0 | ch, 10, max(0, min(127, cfg.pan)), i))
        msgs.append((0.0, -1, 0xB0 | ch, 7, max(0, min(127, master)), i))
        for beat, cc, val in cc_events(sections, st, cfg):
            msgs.append((beat * spb, -1 if val else 0, 0xB0 | ch, cc, val, i))
    for sec in sections:
        for i, cfg in enumerate(tracks):
            ch = channel_of(i, cfg)
            for n in sec.notes[i]:
                msgs.append(((offset + n.start) * spb, 1, 0x90 | ch, n.pitch, n.vel, i))
                msgs.append(((offset + n.start + n.dur) * spb, 0, 0x80 | ch, n.pitch, 0, i))
        offset += sec.total_beats
    msgs.sort(key=lambda m: (m[0], m[1]))
    return msgs


def _flow(name_scale, profile, bpm=62):
    return dict(bpm=bpm, scale=name_scale, bars=8, bpb=4, npb=2, complexity=0.30, population=0.40,
                swing=0.0, humanize=0.5, sevenths=False, flow=profile,
                progs=[[0, 5, 3, 4], [0, 4, 5, 3], [0, 2, 3, 4], [5, 3, 0, 4]] if name_scale == "Major"
                else [[0, 5, 2, 6], [0, 6, 5, 6], [0, 3, 5, 4], [5, 6, 0, 0]],
                tracks=[("Flow", 0, 3, False), ("Pad", 89, 4, True), ("Bass", 32, 2, True),
                        ("Chord", 0, 3, True), ("Arp", 0, 3, True), ("Drums", 0, 3, True)])


PRESETS.update({
    "Flowing Piano (average)": _flow("Major", {'gap': 0.45, 'rate': 4.42, 'low': 0.11, 'high': 0.21, 'low_dur': 2.65, 'mid_dur': 1.85, 'high_dur': 1.05, 'group': 1.96, 'step': 0.19, 'up': 0.59, 'lo': 41, 'hi': 82, 'spread': 5}),
    "Flow 01 - Afternoon Shade": _flow("Major", {'gap': 0.35, 'rate': 4.37, 'low': 0.11, 'high': 0.2, 'low_dur': 2.48, 'mid_dur': 1.39, 'high_dur': 0.74, 'group': 1.7, 'step': 0.19, 'up': 0.64, 'lo': 42, 'hi': 85, 'spread': 6}),
    "Flow 02 - Dew on Leaves": _flow("Minor", {'gap': 0.54, 'rate': 4.36, 'low': 0.14, 'high': 0.14, 'low_dur': 2.13, 'mid_dur': 1.79, 'high_dur': 1.15, 'group': 2.8, 'step': 0.22, 'up': 0.52, 'lo': 38, 'hi': 81, 'spread': 6}),
    "Flow 03 - Fading Light": _flow("Major", {'gap': 0.44, 'rate': 3.8, 'low': 0.09, 'high': 0.25, 'low_dur': 3.0, 'mid_dur': 1.75, 'high_dur': 1.25, 'group': 1.7, 'step': 0.17, 'up': 0.6, 'lo': 42, 'hi': 82, 'spread': 5}),
    "Flow 04 - First Light (Part 2)": _flow("Major", {'gap': 0.47, 'rate': 4.41, 'low': 0.12, 'high': 0.16, 'low_dur': 2.02, 'mid_dur': 1.86, 'high_dur': 1.0, 'group': 1.9, 'step': 0.19, 'up': 0.58, 'lo': 41, 'hi': 81, 'spread': 5}),
    "Flow 05 - First Light": _flow("Major", {'gap': 0.5, 'rate': 4.83, 'low': 0.13, 'high': 0.17, 'low_dur': 2.0, 'mid_dur': 2.0, 'high_dur': 1.3, 'group': 2.0, 'step': 0.2, 'up': 0.6, 'lo': 41, 'hi': 79, 'spread': 5}),
    "Flow 06 - Golden Canopy": _flow("Major", {'gap': 0.47, 'rate': 5.07, 'low': 0.09, 'high': 0.23, 'low_dur': 2.0, 'mid_dur': 1.56, 'high_dur': 0.77, 'group': 2.0, 'step': 0.16, 'up': 0.57, 'lo': 41, 'hi': 84, 'spread': 5}),
    "Flow 07 - Last Birdsong": _flow("Minor", {'gap': 0.37, 'rate': 5.29, 'low': 0.14, 'high': 0.14, 'low_dur': 1.86, 'mid_dur': 1.45, 'high_dur': 0.84, 'group': 1.8, 'step': 0.14, 'up': 0.59, 'lo': 42, 'hi': 78, 'spread': 4}),
    "Flow 08 - Mossy Stones": _flow("Major", {'gap': 0.5, 'rate': 4.6, 'low': 0.11, 'high': 0.24, 'low_dur': 1.51, 'mid_dur': 1.86, 'high_dur': 1.01, 'group': 2.1, 'step': 0.2, 'up': 0.55, 'lo': 43, 'hi': 86, 'spread': 5}),
    "Flow 09 - Quiet Grove (4)": _flow("Major", {'gap': 0.35, 'rate': 3.34, 'low': 0.09, 'high': 0.32, 'low_dur': 5.54, 'mid_dur': 2.92, 'high_dur': 1.43, 'group': 1.6, 'step': 0.21, 'up': 0.68, 'lo': 41, 'hi': 88, 'spread': 6}),
    "Flow 10 - Returning Birds": _flow("Major", {'gap': 0.5, 'rate': 4.11, 'low': 0.12, 'high': 0.24, 'low_dur': 3.91, 'mid_dur': 1.97, 'high_dur': 0.98, 'group': 2.0, 'step': 0.22, 'up': 0.54, 'lo': 40, 'hi': 81, 'spread': 5}),
})


# pad every preset with a 7th track (Strings, muted until you switch it on)
for _p in PRESETS.values():
    while len(_p["tracks"]) < NUM_TRACKS:
        _p["tracks"].append(("Strings", 48, 4, True))


# ---- import chords from a MIDI file ------------------------------------------------------

_KK_MAJOR = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
_KK_MINOR = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]


def read_midi_notes(data):
    """Parse a standard MIDI file. Returns dict(notes=[(start_beat, dur_beat, pitch, vel)],
    bpb, tempo) with times in quarter-note beats. Drum channel is skipped."""
    if data[:4] != b"RIFF" and data[:4] != b"MThd":
        raise ValueError("This is not a MIDI file.")
    if data[:4] == b"RIFF":
        i = data.find(b"MThd")
        if i < 0:
            raise ValueError("This is not a MIDI file.")
        data = data[i:]
    ntrk = int.from_bytes(data[10:12], "big")
    div = int.from_bytes(data[12:14], "big")
    if div & 0x8000:
        raise ValueError("SMPTE-timed MIDI files are not supported.")
    pos = 8 + int.from_bytes(data[4:8], "big")
    notes, bpb, tempo = [], 4, 120.0
    for _ in range(ntrk):
        if data[pos:pos + 4] != b"MTrk":
            break
        ln = int.from_bytes(data[pos + 4:pos + 8], "big")
        trk = data[pos + 8:pos + 8 + ln]
        pos += 8 + ln
        t, j, run = 0, 0, 0
        on = {}
        while j < len(trk):
            d = 0
            while True:
                b = trk[j]; j += 1
                d = (d << 7) | (b & 0x7F)
                if not b & 0x80:
                    break
            t += d
            b = trk[j]
            if b == 0xFF:
                typ = trk[j + 1]; j += 2
                l = 0
                while True:
                    c = trk[j]; j += 1
                    l = (l << 7) | (c & 0x7F)
                    if not c & 0x80:
                        break
                body = trk[j:j + l]; j += l
                if typ == 0x51 and l == 3 and tempo == 120.0:
                    tempo = 60000000.0 / max(1, int.from_bytes(body, "big"))
                elif typ == 0x58 and l >= 2 and not notes:
                    bpb = max(1, body[0] * 4 // (1 << body[1])) if body[1] <= 3 else 4
                continue
            if b in (0xF0, 0xF7):
                l = 0
                j += 1
                while True:
                    c = trk[j]; j += 1
                    l = (l << 7) | (c & 0x7F)
                    if not c & 0x80:
                        break
                j += l
                continue
            if b & 0x80:
                run = b; j += 1
            st_ = run & 0xF0
            ch = run & 0x0F
            if st_ in (0xC0, 0xD0):
                j += 1
                continue
            a, v = trk[j], trk[j + 1]; j += 2
            if ch == 9:
                continue
            if st_ == 0x90 and v > 0:
                on.setdefault((ch, a), []).append((t, v))
            elif st_ == 0x80 or (st_ == 0x90 and v == 0):
                q = on.get((ch, a))
                if q:
                    t0, v0 = q.pop(0)
                    notes.append((t0 / float(div), max(1, t - t0) / float(div), a, v0))
    if not notes:
        raise ValueError("No notes found in this MIDI file.")
    notes.sort()
    return dict(notes=notes, bpb=bpb, tempo=tempo)


def detect_key(notes):
    """Krumhansl-Kessler key finding. Returns (key 0-11, 'Major' or 'Minor')."""
    h = [0.0] * 12
    for s, d, p, v in notes:
        h[p % 12] += d
    best = (-9, 0, "Major")
    for k in range(12):
        for prof, nm in ((_KK_MAJOR, "Major"), (_KK_MINOR, "Minor")):
            a = [h[(k + i) % 12] for i in range(12)]
            ma, mb = sum(a) / 12.0, sum(prof) / 12.0
            num = sum((x - ma) * (y - mb) for x, y in zip(a, prof))
            den = (sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in prof)) ** 0.5
            r = num / den if den else -1
            if r > best[0]:
                best = (r, k, nm)
    return best[1], best[2]


def _detect_window(notes, t0, t1):
    h = [0.0] * 12
    low = [0.0] * 12
    lo_p = 999
    for s, d, p, v in notes:
        a, b = max(s, t0), min(s + d, t1)
        if b > a:
            h[p % 12] += (b - a) * (0.5 + v / 127.0)
            lo_p = min(lo_p, p)
    low_len = sum(min(s + d, t1) - max(s, t0) for s, d, p, v in notes
                  if p == lo_p and min(s + d, t1) > max(s, t0))
    if sum(h) == 0:
        return None
    for s, d, p, v in notes:
        if p <= lo_p + 3 and min(s + d, t1) > max(s, t0):
            low[p % 12] += 1
    tot = sum(h)
    best = None
    for root in range(12):
        for q, iv in QUALITIES.items():
            pcs = set((root + i) % 12 for i in iv)
            inside = sum(h[x] for x in pcs) / tot
            outside = 1 - inside
            missing = sum(1 for x in pcs if h[x] < 0.04 * tot)
            score = inside - 1.5 * outside - 0.12 * missing - 0.03 * len(iv)
            if low[root] > 0:
                score += 0.12
            if q in ("", "m"):
                score += 0.05
            if best is None or score > best[0]:
                best = (score, root, q)
    bass = None
    pcs = set((best[1] + i) % 12 for i in QUALITIES[best[2]])
    if lo_p < 999 and lo_p % 12 != best[1] and lo_p % 12 in pcs and low_len >= 0.3 * (t1 - t0):
        bass = lo_p % 12
    return best[1], best[2], bass


def import_midi_chords(data, max_bars=32):
    """Read a chord-progression MIDI file. Returns dict(chords=[(root_pc, quality)],
    key, scale, bpb, tempo, bars). One chord per bar (empty bars repeat the last one)."""
    m = read_midi_notes(data)
    notes, bpb = m["notes"], m["bpb"]
    key, mode = detect_key(notes)
    end = max(s + d for s, d, p, v in notes)
    bars = max(1, min(max_bars, int(math.ceil(end / bpb - 0.02))))
    out, last = [], None
    for b in range(bars):
        r = _detect_window(notes, b * bpb, (b + 1) * bpb)
        if r is None:
            r = last
        if r is not None:
            last = r
        out.append(r)
    first = next((c for c in out if c), (key, "" if mode == "Major" else "m", None))
    out = [c or first for c in out]
    basses = [c[2] for c in out]
    out = [(c[0], c[1]) for c in out]
    return dict(chords=out, basses=basses, key=key, scale=mode, bpb=bpb, tempo=m["tempo"], bars=bars)


# ---- "Flow" piano: a style profile learned from a reference MIDI file ------------------------

DEFAULT_FLOW = dict(gap=0.40, rate=4.4, low=0.11, high=0.20, low_dur=2.4, mid_dur=1.8, high_dur=1.0, group=1.9,
                    step=0.19, up=0.58, lo=38, hi=88, spread=7)


def _pct(vals, q):
    v = sorted(vals)
    return v[min(len(v) - 1, max(0, int(round(q * (len(v) - 1)))))]


def learn_profile(data):
    """Measure the feel of a piano MIDI file (density, note lengths, layers, register, motion).
    Returns (profile dict, key 0-11, 'Major'/'Minor')."""
    m = read_midi_notes(data)
    n = m["notes"]
    if len(n) < 20:
        raise ValueError("Too few notes to learn from (need at least 20).")
    sp = 60.0 / m["tempo"]
    T = max(s_ + d for s_, d, p, v in n) * sp
    pit = [p for s_, d, p, v in n]

    def layer(a, b):
        q = [d * sp for s_, d, p, v in n if a <= p < b]
        return len(q) / float(len(n)), (S_median(q) if q else 1.5)

    lo_f, lo_d = layer(0, 48)
    _, mi_d = layer(48, 72)
    hi_f, hi_d = layer(72, 128)
    by = {}
    for s_, d, p, v in n:
        by.setdefault(round(s_, 1), []).append(p)
    groups = [len(x) for x in by.values()]
    seq = [max(x) for _, x in sorted(by.items())]
    iv = [b - a for a, b in zip(seq, seq[1:])]
    step = sum(1 for i in iv if abs(i) <= 2) / float(max(1, len(iv)))
    up = sum(1 for i in iv if i > 0) / float(max(1, len(iv)))
    vels = [v for s_, d, p, v in n]
    mv = sum(vels) / float(len(vels))
    spread = (sum((v - mv) ** 2 for v in vels) / float(len(vels))) ** 0.5
    key, mode = detect_key(n)
    ons = sorted(set(round(s_ * sp, 2) for s_, d, p, v in n))
    gaps = [b - a for a, b in zip(ons, ons[1:]) if b - a > 0.12]
    gap = S_median(gaps) if gaps else 0.45
    prof = dict(gap=round(min(1.2, max(0.15, gap)), 2), rate=round(min(8.0, max(0.5, len(n) / T)), 2), low=round(lo_f, 2), high=round(hi_f, 2),
                low_dur=round(min(8.0, max(0.5, lo_d)), 2), mid_dur=round(min(6.0, max(0.3, mi_d)), 2),
                high_dur=round(min(4.0, max(0.2, hi_d)), 2), group=round(sum(groups) / float(len(groups)), 1),
                step=round(step, 2), up=round(up, 2), lo=_pct(pit, 0.03), hi=_pct(pit, 0.97),
                spread=int(max(4, min(12, spread * 0.6))))
    prof["tpl"] = _bar_templates(n, m.get("bpb", 4) or 4)
    return prof, key, mode


def _bar_templates(notes, bpb, limit=40):
    """Cut the upper layer of a piano MIDI into bars; keep only rhythm + contour (not the notes).
    Each template: [(onset_beat, dur_beat, rank), ...] where rank = height among the bar's pitches."""
    bars = {}
    for s_, d, p, v in notes:
        if p >= 55:
            bars.setdefault(int(s_ // bpb), []).append((s_ - int(s_ // bpb) * bpb, d, p))
    out = []
    for b in sorted(bars):
        ev = bars[b]
        if len(ev) < 3:
            continue
        pcs = sorted(set(p for _, _, p in ev))
        rk = dict((p, i) for i, p in enumerate(pcs))
        tpl = [(round(round(o * 8) / 8.0, 3), round(max(0.25, min(float(bpb), d)) * 4 / 4.0, 2), min(9, rk[p]))
               for o, d, p in sorted(ev)]
        out.append(tpl)
    if len(out) > limit:
        out = [out[int(i * len(out) / float(limit))] for i in range(limit)]
    return out


def S_median(v):
    v = sorted(v)
    k = len(v)
    return v[k // 2] if k % 2 else (v[k // 2 - 1] + v[k // 2]) / 2.0


# preset-wide velocity offsets: sleepy styles softer, bright moods a little stronger
for _n, _p in PRESETS.items():
    _l = _n.lower()
    if "sleep" in _l:
        _p["vel"] = -8
    elif _n in ("Peaceful",):
        _p["vel"] = -6
    elif _n in ("Sad", "Dreamy"):
        _p["vel"] = -4
    elif _n in ("Melancholic", "Rainy Day"):
        _p["vel"] = -2
    elif _n in ("Hopeful", "Romantic"):
        _p["vel"] = 3
    elif _n in ("Happy",):
        _p["vel"] = 6
    elif _n in ("Uplifting",):
        _p["vel"] = 8


# Flow presets get a real tune on the (previously muted) 4th track
for _n, _p in PRESETS.items():
    _t = _p.get("tracks")
    if _t and len(_t) >= 4 and _t[0][0] == "Flow" and _t[3][0] == "Chord":
        _p["tracks"] = list(_t[:3]) + [("Tune", 0, 5, False)] + list(_t[4:])


def quality_report(st, tracks, sec):
    """Plain-language checks of one section. Returns a list of text lines."""
    out = []
    piano = ("Flow", "Tune", "Melody", "Chord", "Ballad", "Arp")
    loud = {}
    for cfg, notes in zip(tracks, sec.notes):
        if cfg.mute or not notes:
            continue
        v = sum(n.vel for n in notes) / float(len(notes)) * cfg.vol / 100.0
        loud.setdefault(cfg.mode, []).append(v)
        hi = max(n.pitch for n in notes)
        lo = min(n.pitch for n in notes)
        if cfg.mode in ("Melody", "Tune", "Flow", "Arp") and hi > 91:
            out.append("%s track goes very high (note %d) - may sound thin or sharp. Lower its Octave." % (cfg.mode, hi))
        if cfg.mode in ("Pad", "Strings", "Chord", "Ballad") and lo < 36:
            out.append("%s track has very low notes - may sound muddy." % cfg.mode)
        if cfg.mode in ("Flow", "Tune", "Melody", "Arp"):
            per = {}
            for n in notes:
                b = int(n.start // sec.bpb)
                per.setdefault(b, []).append((round(n.start - b * sec.bpb, 1), n.pitch))
            sig = [tuple(sorted(x)) for x in per.values() if len(x) > 2]
            if len(sig) >= 4 and len(set(sig)) <= len(sig) // 2:
                out.append("%s track repeats the same bar many times - press GO or raise Population / Variety." % cfg.mode)
            secs = sec.bars * sec.bpb * 60.0 / st.bpm
            if secs > 0 and len(notes) / secs > 7.0:
                out.append("%s track is very busy (%.1f notes/sec). Lower Population." % (cfg.mode, len(notes) / secs))
    pv = [x for m in piano for x in loud.get(m, [])]
    bv = loud.get("Bass", [])
    if pv and bv and max(bv) > max(pv) * 0.95:
        out.append("Bass is as loud as the piano. Turn the Bass volume down a little.")
    ch = [(c.root, c.q) for c in sec.chords]
    for i in range(len(ch) - 2):
        if ch[i] == ch[i + 1] == ch[i + 2]:
            out.append("Same chord three bars in a row - press Gen Chords for variety.")
            break
    if not out:
        out.append("Looks good: no obvious problems found in this section.")
    return out


try:
    from styles_data import TPL as _TPL
    for _n, _t in _TPL.items():
        if _n in PRESETS and PRESETS[_n].get("flow") is not None:
            PRESETS[_n]["flow"]["tpl"] = _t
except Exception:
    pass
