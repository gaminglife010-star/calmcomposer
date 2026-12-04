"""CalmComposer v4 - a free MIDI idea generator for calm piano,
piano + nature and relaxing lofi.

7 tracks, sections A-F, clickable chords, live preview (Windows built-in
synth) and MIDI export for your DAW.
"""
import json
import os
import random
import re
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import engine

BG = "#1b1e2b"
BG2 = "#1f2333"
PANEL = "#242838"
FIELD = "#30354b"
FG = "#d6dbe8"
MUTED = "#6b7390"
GRID = "#2f3449"
SEL = "#4a6fa5"
COLORS = ["#8ab4f8", "#f4a8c0", "#9ece6a", "#bb9af7", "#7dcfff", "#e0af68", "#f7768e"]
DIM = "#4a5068"

RULER = 22
LANE = 52
KEY_W = 40
VEL_H = 72
CFG_PATH = os.path.join(os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__)),
                        "calmcomposer_library.txt")   # saved next to the program, not in your user profile
CHORD_H = 34
TL_H = 30
TL_COLORS = {"Intro": "#5b6b8c", "A": "#8ab4f8", "A2": "#6f9be0",
             "B": "#bb9af7", "B2": "#a283e6", "Outro": "#5b6b8c"}
TL_SHORT = {"Intro": "Intro", "A": "Theme", "A2": "Var", "B": "Contrast", "B2": "Var", "Outro": "Outro"}
LEFT_W = 410
DRUM_ROWS = [42, 38, 36]   # hat (top), snare, kick (bottom)


class WinMidi:
    """Tiny wrapper over the Windows built-in MIDI synth (winmm)."""

    def __init__(self):
        self.h = None
        self.ok = False
        if not sys.platform.startswith("win"):
            return
        try:
            import ctypes
            self.winmm = ctypes.windll.winmm
            self.winmm.midiOutOpen.argtypes = [
                ctypes.POINTER(ctypes.c_void_p), ctypes.c_uint,
                ctypes.c_size_t, ctypes.c_size_t, ctypes.c_uint]
            self.winmm.midiOutShortMsg.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            self.winmm.midiOutClose.argtypes = [ctypes.c_void_p]
            handle = ctypes.c_void_p()
            if self.winmm.midiOutOpen(ctypes.byref(handle), 0xFFFFFFFF, 0, 0, 0) == 0:
                self.h = handle
                self.ok = True
        except Exception:
            self.ok = False

    def send(self, status, d1, d2):
        if self.ok:
            self.winmm.midiOutShortMsg(self.h, status | (d1 << 8) | (d2 << 16))

    def silence(self):
        for ch in range(16):
            self.send(0xB0 | ch, 123, 0)
            self.send(0xB0 | ch, 120, 0)

    def close(self):
        if self.ok:
            self.silence()
            self.winmm.midiOutClose(self.h)
            self.ok = False


class App:
    def __init__(self, root):
        self.root = root
        root.title("CalmComposer")
        root.geometry("1400x1060")
        root.minsize(1100, 780)
        root.configure(bg=BG)

        self.midi = WinMidi()
        self.tracks = [engine.TrackCfg() for _ in range(engine.NUM_TRACKS)]
        self.sections = [None] * 6
        self.cur = 0
        self.stop_evt = threading.Event()
        self.thread = None
        self.t0 = 0.0
        self.play_idx = []
        self.play_ranges = []

        self._style()
        self._vars()
        self._build()
        self.apply_preset("Calm Piano")
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.tick()

    # ---- look ------------------------------------------------------------------
    def _style(self):
        s = ttk.Style()
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        s.configure(".", background=PANEL, foreground=FG, fieldbackground=FIELD)
        s.configure("TLabel", background=PANEL, foreground=FG)
        s.configure("TFrame", background=PANEL)
        s.configure("TCheckbutton", background=PANEL, foreground=FG)
        s.map("TCheckbutton", background=[("active", PANEL)])
        s.configure("TButton", padding=5, background=FIELD, foreground=FG)
        s.map("TButton", background=[("active", SEL)])
        s.configure("Go.TButton", font=("Segoe UI", 14, "bold"), padding=12,
                    background="#3b7a57", foreground="#ffffff")
        s.map("Go.TButton", background=[("active", "#4a9b6e")])
        s.configure("Small.TButton", padding=1)
        s.configure("TCombobox", fieldbackground=FIELD, background=FIELD, foreground=FG,
                    arrowcolor=FG, selectbackground=FIELD, selectforeground=FG)
        s.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", FG)],
              selectbackground=[("readonly", FIELD)], selectforeground=[("readonly", FG)])
        s.configure("TSpinbox", fieldbackground=FIELD, foreground=FG, arrowcolor=FG)
        s.configure("TEntry", fieldbackground=FIELD, foreground=FG)
        s.configure("Horizontal.TScale", background=PANEL, troughcolor=FIELD)
        self.root.option_add("*TCombobox*Listbox.background", FIELD)
        self.root.option_add("*TCombobox*Listbox.foreground", FG)
        self.root.option_add("*TCombobox*Listbox.selectBackground", SEL)

    def _vars(self):
        self.preset = tk.StringVar(value="Calm Piano")
        self.mood = tk.StringVar(value="")
        self.platform = tk.StringVar(value="")
        self.length = tk.StringVar(value="3 min")
        self.full = None
        self.full_parts = []
        self.full_bpm = 0
        self.play_full = False
        self.tl_x0, self.tl_w, self.tl_y0 = 6, 100, 0
        self.active = "Calm Piano"
        self.sel = 0
        self.vdrag = None
        self.vdev = tk.IntVar(value=18)
        self.vr0 = tk.IntVar(value=100)
        self.vr1 = tk.IntVar(value=127)
        self.cur_progs = None
        self.key = tk.StringVar(value="C")
        self.scale = tk.StringVar(value="Major")
        self.bpm = tk.IntVar(value=68)
        self.bars = tk.IntVar(value=8)
        self.bpb = tk.IntVar(value=4)
        self.npb = tk.IntVar(value=2)
        self.ext = tk.StringVar(value="Triads")
        self.cx = tk.DoubleVar(value=0.3)
        self.pop = tk.DoubleVar(value=0.35)
        self.swing = tk.DoubleVar(value=0.0)
        self.human = tk.DoubleVar(value=0.4)
        self.seed = tk.StringVar(value="1")
        self.lock = tk.BooleanVar(value=False)
        self.loop = tk.BooleanVar(value=True)
        self.song_mode = tk.BooleanVar(value=False)
        self.sec_var = tk.IntVar(value=0)
        self.tv = []
        for _ in range(engine.NUM_TRACKS):
            self.tv.append(dict(
                mode=tk.StringVar(value="Melody"), inst=tk.StringVar(value="Acoustic Piano"),
                oct=tk.IntVar(value=3), vol=tk.IntVar(value=100),
                mute=tk.BooleanVar(value=False), solo=tk.BooleanVar(value=False)))

    # ---- layout ----------------------------------------------------------------
    def _build(self):
        root = self.root

        # top bar
        top = ttk.Frame(root, padding=(10, 8))
        top.pack(side="top", fill="x")
        styles = [n for n, p in engine.PRESETS.items() if not p.get("mood") and not p.get("platform")]
        platforms = [n for n, p in engine.PRESETS.items() if p.get("platform")]
        moods = [n for n, p in engine.PRESETS.items() if p.get("mood")]
        ttk.Label(top, text="Style").pack(side="left")
        pc = ttk.Combobox(top, textvariable=self.preset, values=styles, state="readonly", width=14)
        pc.pack(side="left", padx=(6, 12))
        pc.bind("<<ComboboxSelected>>", lambda e: self.pick_style())
        ttk.Label(top, text="Mood").pack(side="left")
        mc = ttk.Combobox(top, textvariable=self.mood, values=moods, state="readonly", width=12)
        mc.pack(side="left", padx=(6, 16))
        mc.bind("<<ComboboxSelected>>", lambda e: self.pick_mood())
        ttk.Label(top, text="Section").pack(side="left", padx=(0, 6))
        for i, letter in enumerate("ABCDEF"):
            tk.Radiobutton(top, text=letter, variable=self.sec_var, value=i, indicatoron=False,
                           width=3, command=self.on_section, bg=FIELD, fg=FG, selectcolor=SEL,
                           activebackground=SEL, activeforeground=FG, relief="flat",
                           highlightthickness=0).pack(side="left", padx=1)
        ttk.Checkbutton(top, text="Song mode (play A to F)", variable=self.song_mode).pack(side="left", padx=(14, 0))
        ttk.Checkbutton(top, text="Loop", variable=self.loop).pack(side="left", padx=(10, 0))
        ttk.Button(top, text="Play / Stop", command=self.toggle_play).pack(side="left", padx=(16, 4))
        ttk.Button(top, text="Export section", command=lambda: self.export(False)).pack(side="left", padx=4)
        ttk.Button(top, text="Export song", command=lambda: self.export(True)).pack(side="left", padx=4)
        self.status = tk.Label(top, text="", bg=PANEL, fg=MUTED, anchor="e")
        self.status.pack(side="right", fill="x", expand=True)

        # release bar: platform preset, target length, full track
        rel = ttk.Frame(root, padding=(10, 0, 10, 8))
        rel.pack(side="top", fill="x")
        ttk.Label(rel, text="Release").pack(side="left")
        ttk.Label(rel, text="Platform").pack(side="left", padx=(12, 4))
        plc = ttk.Combobox(rel, textvariable=self.platform, values=platforms, state="readonly", width=14)
        plc.pack(side="left")
        plc.bind("<<ComboboxSelected>>", lambda e: self.pick_platform())
        ttk.Label(rel, text="Length").pack(side="left", padx=(12, 4))
        ttk.Combobox(rel, textvariable=self.length, values=["3 min", "5 min", "10 min", "30 min", "60 min", "120 min"],
                     state="readonly", width=8).pack(side="left")
        ttk.Button(rel, text="Build full track", command=self.build_full).pack(side="left", padx=(12, 4))
        ttk.Button(rel, text="Play / Stop full", command=self.toggle_full).pack(side="left", padx=4)
        ttk.Button(rel, text="Export full track", command=self.export_full).pack(side="left", padx=4)
        self.full_info = tk.Label(rel, text="", bg=PANEL, fg=MUTED, anchor="w")
        self.full_info.pack(side="left", padx=10)

        # bottom panel (packed before the middle so it is never cut off)
        bot = ttk.Frame(root, padding=10)
        bot.pack(side="bottom", fill="x")
        ctl = ttk.Frame(bot)
        ctl.pack(side="left", fill="x", expand=True)
        btns = ttk.Frame(bot)
        btns.pack(side="right", padx=(10, 0))

        def fld(parent, label, make):
            f = ttk.Frame(parent)
            ttk.Label(f, text=label).pack(anchor="w")
            w = make(f)
            w.pack(fill="x")
            f.pack(side="left", padx=6)
            return w

        def combo(var, values, width, handler):
            def make(f):
                c = ttk.Combobox(f, textvariable=var, values=values, state="readonly", width=width)
                c.bind("<<ComboboxSelected>>", lambda e: handler())
                return c
            return make

        def slider(var):
            def make(f):
                sc = ttk.Scale(f, from_=0, to=1, variable=var, length=150)
                sc.bind("<ButtonRelease-1>", lambda e: self.regen_same())
                return sc
            return make

        r1 = ttk.Frame(ctl)
        r1.pack(anchor="w")
        fld(r1, "Key", combo(self.key, engine.NOTE_NAMES, 5, self.regen_same))
        fld(r1, "Scale", combo(self.scale, list(engine.SCALES), 16, self.on_scale))
        sp = fld(r1, "Tempo (BPM)", lambda f: ttk.Spinbox(f, from_=40, to=160, textvariable=self.bpm,
                                                         width=6, command=self.restart_if_playing))
        sp.bind("<Return>", lambda e: self.restart_if_playing())
        fld(r1, "Bars", combo(self.bars, [4, 8, 16, 32], 5, self.regen_same))
        fld(r1, "Beats per bar", combo(self.bpb, [3, 4, 5, 6], 5, self.regen_same))
        fld(r1, "Notes per beat", combo(self.npb, [1, 2, 3, 4], 5, self.regen_same))
        fld(r1, "Chords", combo(self.ext, ["Triads", "7th chords"], 10, self.regen_same))

        r2 = ttk.Frame(ctl)
        r2.pack(anchor="w", pady=(8, 0))
        fld(r2, "Complexity", slider(self.cx))
        fld(r2, "Population", slider(self.pop))
        fld(r2, "Swing", slider(self.swing))
        fld(r2, "Humanize", slider(self.human))

        def seed_box(f):
            box = ttk.Frame(f)
            ttk.Entry(box, textvariable=self.seed, width=9).pack(side="left")
            ttk.Checkbutton(box, text="Lock", variable=self.lock).pack(side="left", padx=4)
            return box
        fld(r2, "Seed", seed_box)

        r3 = ttk.Frame(ctl)
        r3.pack(anchor="w", pady=(8, 0), fill="x")
        pf = ttk.Frame(r3)
        pf.pack(side="left", padx=6, fill="x", expand=True)
        ttk.Label(pf, text="Chord progression  (type chords, one per bar, e.g.  C Am F G  or  Dm7 G7 Cmaj7)"
                  ).pack(anchor="w")
        prow = ttk.Frame(pf)
        prow.pack(anchor="w", fill="x")
        self.prog_text = tk.StringVar()
        self.prog_entry = ttk.Entry(prow, textvariable=self.prog_text, width=62)
        self.prog_entry.pack(side="left")
        self.prog_entry.bind("<Return>", lambda e: self.apply_progression())
        ttk.Button(prow, text="Apply chords", command=self.apply_progression).pack(side="left", padx=6)
        ttk.Button(prow, text="Import MIDI chords", command=self.import_midi).pack(side="left")
        ttk.Button(prow, text="MIDI Library...", command=self.open_library).pack(side="left", padx=6)

        ttk.Button(btns, text="GO", style="Go.TButton", command=self.go, width=14).pack(fill="x")
        ttk.Button(btns, text="Gen Chords", command=self.gen_chords).pack(fill="x", pady=(6, 0))
        ttk.Button(btns, text="Gen Variation", command=self.gen_variation).pack(fill="x", pady=(4, 0))

        # middle: track rows (left) + lanes canvas (right)
        mid = tk.Frame(root, bg=BG)
        mid.pack(side="top", fill="both", expand=True)
        left = tk.Frame(mid, bg=PANEL, width=LEFT_W)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        tk.Frame(left, bg=PANEL, height=RULER).pack(fill="x")
        for i in range(engine.NUM_TRACKS):
            self._track_row(left, i)
        cf = tk.Frame(left, bg=PANEL, height=CHORD_H)
        cf.pack(fill="x")
        cf.pack_propagate(False)
        tk.Label(cf, text="Chords  (click a chord to change it)", bg=PANEL, fg=MUTED).pack(anchor="w", padx=10, pady=8)

        right = tk.Frame(mid, bg=BG)
        right.pack(side="left", fill="both", expand=True)
        self.canvas = tk.Canvas(right, bg=BG, highlightthickness=0,
                                height=RULER + engine.NUM_TRACKS * LANE + CHORD_H + 58)
        self.canvas.pack(side="top", fill="x")
        self.canvas.bind("<Configure>", lambda e: self.redraw())
        self.canvas.bind("<Button-1>", self.on_click)
        self.root.after(200, lambda: self.roll.bind("<Configure>", lambda e: self.redraw_roll()))

        self.roll = tk.Canvas(right, bg=BG, highlightthickness=0, height=200)
        self.roll.pack(side="top", fill="both", expand=True)
        self.roll.bind("<Button-1>", self.roll_click)
        vbar = tk.Frame(right, bg=PANEL)
        vbar.pack(side="top", fill="x")
        self.vel_title = tk.Label(vbar, text="Velocity", bg=PANEL, fg=FG, font=("Segoe UI", 9, "bold"))
        self.vel_title.pack(side="left", padx=(8, 12), pady=3)
        ttk.Button(vbar, text="Randomize", style="Small.TButton", command=self.vel_randomize).pack(side="left")
        tk.Label(vbar, text="Deviation", bg=PANEL, fg=MUTED).pack(side="left", padx=(8, 3))
        ttk.Spinbox(vbar, from_=0, to=64, textvariable=self.vdev, width=4).pack(side="left")
        ttk.Button(vbar, text="Ramp", style="Small.TButton", command=self.vel_ramp).pack(side="left", padx=(16, 4))
        ttk.Spinbox(vbar, from_=1, to=127, textvariable=self.vr0, width=4).pack(side="left")
        tk.Label(vbar, text="to", bg=PANEL, fg=MUTED).pack(side="left", padx=3)
        ttk.Spinbox(vbar, from_=1, to=127, textvariable=self.vr1, width=4).pack(side="left")
        tk.Label(vbar, text="drag the dots to change a note's velocity", bg=PANEL, fg=MUTED).pack(side="right", padx=8)
        self.vcanvas = tk.Canvas(right, bg=BG2, highlightthickness=0, height=VEL_H)
        self.vcanvas.pack(side="top", fill="x")
        self.vcanvas.bind("<Button-1>", self.vel_press)
        self.vcanvas.bind("<B1-Motion>", self.vel_drag)
        self.vcanvas.bind("<ButtonRelease-1>", self.vel_release)

        if not self.midi.ok:
            self.status.config(text="Preview: Windows only")

    def _track_row(self, parent, i):
        v = self.tv[i]
        row = tk.Frame(parent, bg=PANEL, height=LANE, highlightthickness=0)
        row.pack(fill="x")
        row.pack_propagate(False)
        line1 = tk.Frame(row, bg=PANEL)
        line1.pack(fill="x", padx=6, pady=(2, 0))
        nb = tk.Label(line1, text=str(i + 1), bg=COLORS[i], fg="#10131c", width=2,
                      font=("Segoe UI", 9, "bold"), cursor="hand2")
        nb.pack(side="left", padx=(0, 4))
        nb.bind("<Button-1>", lambda e, i=i: self.select_track(i))
        mc = ttk.Combobox(line1, textvariable=v["mode"], values=engine.MODES, state="readonly", width=7)
        mc.pack(side="left")
        mc.bind("<<ComboboxSelected>>", lambda e, i=i: self.on_mode(i))
        ic = ttk.Combobox(line1, textvariable=v["inst"], values=list(engine.INSTRUMENTS),
                          state="readonly", width=14)
        ic.pack(side="left", padx=4)
        ic.bind("<<ComboboxSelected>>", lambda e, i=i: self.on_inst(i))
        ttk.Checkbutton(line1, text="M", variable=v["mute"], command=lambda i=i: self.on_mix(i)).pack(side="left")
        ttk.Checkbutton(line1, text="S", variable=v["solo"], command=lambda i=i: self.on_mix(i)).pack(side="left")
        ttk.Button(line1, text="New", width=4, style="Small.TButton",
                   command=lambda i=i: self.regen_one(i)).pack(side="left", padx=(4, 0))
        line2 = tk.Frame(row, bg=PANEL)
        line2.pack(fill="x", padx=6, pady=(1, 0))
        tk.Label(line2, text="Octave", bg=PANEL, fg=MUTED).pack(side="left", padx=(24, 4))
        sb = ttk.Spinbox(line2, from_=-2, to=7, textvariable=v["oct"], width=3,
                         command=lambda i=i: self.on_oct(i))
        sb.pack(side="left")
        sb.bind("<Return>", lambda e, i=i: self.on_oct(i))
        tk.Label(line2, text="Volume", bg=PANEL, fg=MUTED).pack(side="left", padx=(14, 4))
        sc = ttk.Scale(line2, from_=0, to=127, variable=v["vol"], length=130,
                       command=lambda val, i=i: self.on_mix(i))
        sc.pack(side="left")

    # ---- settings <-> widgets ----------------------------------------------------
    def settings(self):
        def geti(var, default):
            try:
                return int(var.get())
            except (tk.TclError, ValueError):
                return default
        return engine.Settings(
            key=engine.NOTE_NAMES.index(self.key.get()), scale=self.scale.get(),
            bpm=max(40, min(160, geti(self.bpm, 68))), bars=geti(self.bars, 8),
            bpb=geti(self.bpb, 4), npb=geti(self.npb, 2),
            complexity=float(self.cx.get()), population=float(self.pop.get()),
            swing=float(self.swing.get()), humanize=float(self.human.get()),
            sevenths=self.ext.get() != "Triads", progs=self.cur_progs)

    def sync_track(self, i):
        cfg, v = self.tracks[i], self.tv[i]
        cfg.mode = v["mode"].get()
        cfg.program = engine.INSTRUMENTS.get(v["inst"].get(), 0)
        try:
            cfg.octave = max(0, min(8, int(v["oct"].get()) + 1))   # shown like Ableton: C3 = 60
        except (tk.TclError, ValueError):
            pass
        cfg.vol = int(float(v["vol"].get()))
        cfg.mute = bool(v["mute"].get())
        cfg.solo = bool(v["solo"].get())

    def pick_style(self):
        self.mood.set("")
        self.platform.set("")
        self.apply_preset(self.preset.get())

    def pick_mood(self):
        self.preset.set("")
        self.platform.set("")
        self.apply_preset(self.mood.get())

    def pick_platform(self):
        self.preset.set("")
        self.mood.set("")
        self.apply_preset(self.platform.get())

    def on_scale(self):
        self.cur_progs = None      # a hand-picked scale uses that scale's own progressions
        self.regen_same()

    def apply_preset(self, name):
        pr = engine.PRESETS[name]
        self.active = name
        self.cur_progs = pr.get("progs")
        if pr.get("length"):
            self.length.set("%d min" % pr["length"])
        self.scale.set(pr["scale"])
        self.bpm.set(pr["bpm"])
        self.bars.set(pr["bars"])
        self.bpb.set(pr["bpb"])
        self.npb.set(pr["npb"])
        self.cx.set(pr["complexity"])
        self.pop.set(pr["population"])
        self.swing.set(pr["swing"])
        self.human.set(pr["humanize"])
        self.ext.set("7th chords" if pr["sevenths"] else "Triads")
        for i, (mode, prog, octv, muted) in enumerate(pr["tracks"]):
            v = self.tv[i]
            v["mode"].set(mode)
            v["inst"].set(engine.PROGRAM_NAME.get(prog, "Acoustic Piano"))
            v["oct"].set(octv - 1)
            v["vol"].set(100)
            v["mute"].set(muted)
            v["solo"].set(False)
            self.sync_track(i)
            self.tracks[i].regen = 0
        self.sections = [None] * 6
        self.cur = 0
        self.sec_var.set(0)
        self.full = None
        self.full_parts = []
        self.full_info.config(text="")
        self.go()

    # ---- generation ---------------------------------------------------------------
    def current(self):
        return self.sections[self.cur]

    def go(self):
        was = self.is_playing() and not self.play_full
        try:
            seed = int(self.seed.get())
        except ValueError:
            seed = None
        if seed is None or not self.lock.get():
            seed = random.randrange(1, 999999)
        self.seed.set(str(seed))
        for i in range(engine.NUM_TRACKS):
            self.sync_track(i)
        self.sections[self.cur] = engine.generate_section(self.settings(), self.tracks, seed)
        self.redraw()
        if was:
            self.play()

    def regen_same(self):
        sec = self.current()
        if sec is None:
            return self.go()
        for i in range(engine.NUM_TRACKS):
            self.sync_track(i)
        was = self.is_playing() and not self.play_full
        self.sections[self.cur] = engine.regenerate(sec, self.settings(), self.tracks)
        self.redraw()
        if was:
            self.play()

    def regen_one(self, i):
        sec = self.current()
        if sec is None:
            return
        self.sync_track(i)
        engine.regen_track(sec, self.settings(), self.tracks, i)
        self.redraw()
        self.restart_if_playing()

    def gen_chords(self):
        sec = self.current()
        if sec is None:
            return self.go()
        st = self.settings()
        chords = engine.gen_chords(st, random.Random(random.randrange(1 << 30)), sec.bars)
        engine.set_chords(sec, st, self.tracks, chords)
        self.redraw()
        self.restart_if_playing()

    def gen_variation(self):
        sec = self.current()
        if sec is None:
            return self.go()
        engine.vary(sec, self.settings(), self.tracks)
        self.redraw()
        self.restart_if_playing()

    def on_mode(self, i):
        self.sync_track(i)
        self.regen_one(i)

    def on_oct(self, i):
        self.sync_track(i)
        self.regen_one(i)

    def on_inst(self, i):
        self.sync_track(i)
        cfg = self.tracks[i]
        if cfg.mode != "Drums":
            self.midi.send(0xC0 | engine.channel_of(i, cfg), cfg.program, 0)

    def on_mix(self, i):
        self.sync_track(i)
        self.redraw()

    def on_section(self):
        self.cur = self.sec_var.get()
        if self.sections[self.cur] is None:
            self.go()
        else:
            self.seed.set(str(self.sections[self.cur].seed))
            self.redraw()
            if not self.song_mode.get():
                self.restart_if_playing()

    # ---- playback ---------------------------------------------------------------------
    def is_playing(self):
        return self.thread is not None and self.thread.is_alive()

    def toggle_play(self):
        if self.is_playing():
            self.stop()
        else:
            self.play()

    def restart_if_playing(self):
        if self.is_playing() and not self.play_full:
            self.play()

    def audible(self, i):
        return engine.audible(self.tracks)[i]

    def play(self, full=False):
        if not self.midi.ok:
            messagebox.showinfo("Preview", "Live preview works on Windows only.\nUse Export instead.")
            return
        st = self.settings()
        if full:
            if not self.full:
                return
            secs = list(self.full)
            idx = [-1] * len(secs)
        else:
            if self.song_mode.get():
                idx = [k for k, s in enumerate(self.sections) if s is not None]
            else:
                idx = [self.cur] if self.current() else []
            if not idx:
                return
            secs = [self.sections[k] for k in idx]
        self.stop()
        self.play_full = full
        msgs = engine.to_messages(secs, st, self.tracks)
        spb = 60.0 / st.bpm
        ranges, acc = [], 0.0
        for k, s in zip(idx, secs):
            ranges.append((acc, acc + s.total_beats * spb, k))
            acc += s.total_beats * spb
        length = acc
        self.play_idx, self.play_ranges = idx, ranges
        self.stop_evt = stop = threading.Event()

        for i, cfg in enumerate(self.tracks):
            if cfg.mode != "Drums":
                self.midi.send(0xC0 | engine.channel_of(i, cfg), cfg.program, 0)

        def run():
            while not stop.is_set():
                self.t0 = time.perf_counter()
                for t, _, status, d1, d2, tr in msgs:
                    while not stop.is_set():
                        wait = t - (time.perf_counter() - self.t0)
                        if wait <= 0:
                            break
                        time.sleep(min(0.005, wait))
                    if stop.is_set():
                        break
                    if status & 0xF0 == 0x90:
                        if not self.audible(tr):
                            continue
                        d2 = engine.eff_vel(d2, self.tracks[tr])
                    self.midi.send(status, d1, d2)
                while not stop.is_set() and time.perf_counter() - self.t0 < length:
                    time.sleep(0.005)
                if not self.loop.get():
                    break
            self.midi.silence()

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()

    def stop(self):
        self.stop_evt.set()
        if self.thread is not None:
            self.thread.join(timeout=1.0)
        self.thread = None
        self.midi.silence()

    def tick(self):
        c = self.canvas
        c.itemconfigure("ph", state="hidden")
        c.itemconfigure("tph", state="hidden")
        self.vcanvas.itemconfigure("vph", state="hidden")
        self.roll.itemconfigure("rph", state="hidden")
        if self.is_playing() and self.play_ranges:
            total = self.play_ranges[-1][1]
            pos = (time.perf_counter() - self.t0) % total
            if self.play_full:
                x = self.tl_x0 + pos / total * self.tl_w
                c.coords("tph", x, self.tl_y0 - 4, x, self.tl_y0 + TL_H + 4)
                c.itemconfigure("tph", state="normal")
                self.full_info.config(text="Playing %s / %s" % (self.clock(pos), self.clock(total)))
            else:
                for a_, b_, k in self.play_ranges:
                    if a_ <= pos < b_:
                        if k >= 0 and k != self.cur:
                            self.cur = k
                            self.sec_var.set(k)
                            self.seed.set(str(self.sections[k].seed))
                            self.redraw()
                        x = KEY_W + (pos - a_) / (b_ - a_) * (c.winfo_width() - KEY_W)
                        c.coords("ph", x, 0, x, c.winfo_height())
                        c.itemconfigure("ph", state="normal")
                        self.vcanvas.coords("vph", x, 0, x, VEL_H)
                        self.vcanvas.itemconfigure("vph", state="normal")
                        rw = self.roll.winfo_width()
                        rx = KEY_W + 24 + (pos - a_) / (b_ - a_) * (rw - KEY_W - 24)
                        self.roll.coords("rph", rx, 0, rx, self.roll.winfo_height())
                        self.roll.itemconfigure("rph", state="normal")
                        break
        self.root.after(30, self.tick)

    @staticmethod
    def clock(sec):
        sec = int(sec)
        return "%d:%02d" % (sec // 60, sec % 60)

    # ---- full track (Spotify single / YouTube long video) ---------------------------
    def minutes(self):
        try:
            return int(self.length.get().split()[0])
        except (ValueError, IndexError):
            return 3

    def build_full(self):
        sec = self.current()
        if sec is None:
            self.go()
            sec = self.current()
        for i in range(engine.NUM_TRACKS):
            self.sync_track(i)
        st = self.settings()
        self.full, self.full_parts = engine.build_arrangement(
            st, self.tracks, self.minutes() * 60, sec.chords, sec.seed)
        self.full_bpm = st.bpm
        total = self.full_parts[-1][4]
        self.full_info.config(text="Full track %s  -  %d sections (your chords are the Theme)" %
                              (self.clock(total), len(self.full)))
        self.redraw()

    def ensure_full(self):
        if self.full is None or self.full_bpm != self.settings().bpm:
            self.build_full()
        return self.full is not None

    def toggle_full(self):
        if self.is_playing() and self.play_full:
            self.stop()
            return
        if self.ensure_full():
            self.play(full=True)

    def export_full(self):
        if not self.ensure_full():
            return
        for i in range(engine.NUM_TRACKS):
            self.sync_track(i)
        name = "%s_%s_%dmin.mid" % (self.active.replace(" + ", "_").replace(" & ", "_").replace(" ", "_"),
                                    self.key.get().replace("#", "s"), self.minutes())
        path = filedialog.asksaveasfilename(defaultextension=".mid", initialfile=name,
                                            filetypes=[("MIDI file", "*.mid")])
        if not path:
            return
        with open(path, "wb") as f:
            f.write(engine.to_midi(self.full, self.settings(), self.tracks))
        self.status.config(text="Saved: " + path)

    # ---- export ------------------------------------------------------------------------
    def export(self, whole_song):
        if whole_song:
            secs = [s for s in self.sections if s is not None]
        else:
            secs = [self.current()] if self.current() else []
        if not secs:
            return
        for i in range(engine.NUM_TRACKS):
            self.sync_track(i)
        name = "%s_%s_%s.mid" % (self.active.replace(" + ", "_").replace(" ", "_"),
                                 self.key.get().replace("#", "s"),
                                 "song" if whole_song else "section%s" % "ABCDEF"[self.cur])
        path = filedialog.asksaveasfilename(defaultextension=".mid", initialfile=name,
                                            filetypes=[("MIDI file", "*.mid")])
        if not path:
            return
        with open(path, "wb") as f:
            f.write(engine.to_midi(secs, self.settings(), self.tracks))
        self.status.config(text="Saved: " + path)

    # ---- piano roll ------------------------------------------------------------------
    def lane_range(self, i, sec):
        cfg = self.tracks[i]
        notes = sec.notes[i]
        if notes:
            lo = min(n.pitch for n in notes) - 1
            hi = max(n.pitch for n in notes) + 1
        else:
            base = 12 * (cfg.octave + 1) + engine.NOTE_NAMES.index(self.key.get())
            lo, hi = base - 2, base + 14
        if hi - lo < 12:
            mid = (hi + lo) // 2
            lo, hi = mid - 6, mid + 6
        return lo, hi

    def xb(self, beat, total, w):
        return KEY_W + beat / total * (w - KEY_W)

    def draw_keys(self, c, i, y0, lo, hi, rh, color):
        for p in range(lo, hi + 1):
            y = y0 + 2 + (hi - p) * rh
            black = p % 12 in (1, 3, 6, 8, 10)
            c.create_rectangle(0, y, KEY_W - 2 if not black else KEY_W * 0.62, y + max(rh - 0.4, 1.5),
                               fill="#12141c" if black else "#dfe2ec", outline="")
            if p % 12 == 0:
                c.create_text(KEY_W - 5, y + rh / 2, text="C%d" % (p // 12 - 2), anchor="e",
                              fill="#2a2f45", font=("Segoe UI", 7, "bold"))
                c.create_line(KEY_W, y + rh, c.winfo_width(), y + rh, fill="#2c3147")

    def redraw(self):
        c = self.canvas
        c.delete("all")
        w = c.winfo_width()
        if w < 50:
            return
        sec = self.current()
        ok = engine.audible(self.tracks)
        for i in range(engine.NUM_TRACKS):
            y0 = RULER + i * LANE
            c.create_rectangle(0, y0, w, y0 + LANE - 1, fill=BG if i % 2 == 0 else BG2, outline="")
        if sec is None:
            c.create_line(0, 0, 0, 10, fill="#ffffff", tags="ph", state="hidden")
            self.redraw_vel()
            return
        total = sec.total_beats
        height = RULER + engine.NUM_TRACKS * LANE + CHORD_H
        for i, cfg in enumerate(self.tracks):
            y0 = RULER + i * LANE
            if cfg.mode == "Drums":
                for r_, nm in enumerate(("HH", "SN", "KD")):
                    ly = y0 + 3 + r_ * (LANE - 6) / 3.0
                    c.create_rectangle(0, ly + 1, KEY_W - 2, ly + (LANE - 6) / 3.0 - 1, fill="#dfe2ec", outline="")
                    c.create_text(KEY_W - 5, ly + (LANE - 6) / 6.0, text=nm, anchor="e", fill="#2a2f45",
                                  font=("Segoe UI", 7, "bold"))
            else:
                lo, hi = self.lane_range(i, sec)
                self.draw_keys(c, i, y0, lo, hi, (LANE - 4) / float(hi - lo + 1), COLORS[i])
        for beat in range(total + 1):
            x = self.xb(beat, total, w)
            bar = beat % sec.bpb == 0
            c.create_line(x, RULER if not bar else 0, x, height, fill=GRID if bar else "#262a3c")
            if bar and beat < total:
                c.create_text(x + 4, 4, text=str(beat // sec.bpb + 1), anchor="nw", fill=MUTED)
        for i, cfg in enumerate(self.tracks):
            y0 = RULER + i * LANE
            color = COLORS[i] if ok[i] else DIM
            if cfg.mode == "Drums":
                lane = (LANE - 6) / 3.0
                for n in sec.notes[i]:
                    x = self.xb(n.start, total, w)
                    row = DRUM_ROWS.index(n.pitch) if n.pitch in DRUM_ROWS else 1
                    ly = y0 + 3 + row * lane
                    c.create_rectangle(x, ly + 1, x + 4, ly + lane - 1, fill=color, outline="")
            else:
                lo, hi = self.lane_range(i, sec)
                rh = (LANE - 4) / float(hi - lo + 1)
                for n in sec.notes[i]:
                    x0 = self.xb(n.start, total, w)
                    x1 = self.xb(n.start + n.dur, total, w)
                    y = y0 + 2 + (hi - n.pitch) * rh
                    c.create_rectangle(x0, y, max(x1 - 1, x0 + 2), y + max(rh - 0.5, 2),
                                       fill=color, outline="")
        y0 = RULER + self.sel * LANE
        c.create_rectangle(1, y0, w - 1, y0 + LANE - 1, outline=COLORS[self.sel], width=2)
        st = self.settings()
        top = RULER + engine.NUM_TRACKS * LANE
        c.create_text(KEY_W / 2, top + CHORD_H / 2, text="Chords", fill=MUTED, font=("Segoe UI", 8))
        for b, deg in enumerate(sec.chords):
            x0 = self.xb(b * sec.bpb, total, w)
            x1 = self.xb((b + 1) * sec.bpb, total, w)
            c.create_rectangle(x0 + 2, top + 3, x1 - 2, top + CHORD_H - 3, fill=FIELD, outline="")
            c.create_text((x0 + x1) / 2, top + CHORD_H / 2, text=engine.chord_name_for(st, deg),
                          fill=FG, font=("Segoe UI", 10, "bold"))
        self.draw_timeline(w, height)
        c.create_line(0, 0, 0, height, fill="#ffffff", tags="ph", state="hidden")
        c.create_line(0, 0, 0, 10, fill="#ffffff", width=2, tags="tph", state="hidden")
        if self.root.focus_get() is not self.prog_entry:
            self.prog_text.set("  ".join(engine.chord_label(st, ch) for ch in sec.chords))
        self.redraw_vel()
        self.redraw_roll()

    # ---- big piano roll of the selected track ---------------------------------------
    def roll_range(self, i, sec):
        lo, hi = self.lane_range(i, sec)
        while hi - lo < 23:
            lo -= 1
            hi += 1
        return lo, hi

    def redraw_roll(self):
        c = self.roll
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        sec = self.current()
        if w < 60 or sec is None:
            return
        i = self.sel
        cfg = self.tracks[i]
        color = COLORS[i] if self.audible(i) else DIM
        total = sec.total_beats
        if cfg.mode == "Drums":
            rows = ("HH  hi-hat", "SN  snare", "KD  kick")
            rh = (h - 4) / 3.0
            for r_, nm in enumerate(rows):
                y = 2 + r_ * rh
                c.create_rectangle(0, y, KEY_W + 24, y + rh - 1, fill="#dfe2ec", outline="")
                c.create_text(6, y + rh / 2, text=nm[:2], anchor="w", fill="#2a2f45", font=("Segoe UI", 9, "bold"))
                c.create_line(KEY_W + 24, y + rh, w, y + rh, fill="#2c3147")
            kw = KEY_W + 24
            for n in sec.notes[i]:
                row = DRUM_ROWS.index(n.pitch) if n.pitch in DRUM_ROWS else 1
                x = kw + n.start / total * (w - kw)
                y = 2 + row * rh
                c.create_rectangle(x, y + 3, x + 8, y + rh - 4, fill=color, outline="")
        else:
            lo, hi = self.roll_range(i, sec)
            rh = (h - 4) / float(hi - lo + 1)
            kw = KEY_W + 24
            for p in range(lo, hi + 1):
                y = 2 + (hi - p) * rh
                black = p % 12 in (1, 3, 6, 8, 10)
                c.create_rectangle(kw, y, w, y + rh, fill="#191c29" if black else BG2, outline="")
                c.create_line(kw, y, w, y, fill="#2c3147" if p % 12 == 0 else "#242839")
                c.create_rectangle(0, y, kw - 2 if not black else kw * 0.62, y + max(rh - 0.6, 1),
                                   fill="#12141c" if black else "#dfe2ec", outline="")
                if not black and (p % 12 == 0 or rh >= 13):
                    c.create_text(kw - 5, y + rh / 2, anchor="e", fill="#2a2f45",
                                  text="%s%d" % (engine.CHORD_NAMES[p % 12], p // 12 - 2),
                                  font=("Segoe UI", 8, "bold" if p % 12 == 0 else "normal"))
            for beat in range(total + 1):
                x = kw + beat / total * (w - kw)
                c.create_line(x, 0, x, h, fill=GRID if beat % sec.bpb == 0 else "#262a3c")
            for n in sec.notes[i]:
                x0 = kw + n.start / total * (w - kw)
                x1 = kw + (n.start + n.dur) / total * (w - kw)
                y = 2 + (hi - n.pitch) * rh
                c.create_rectangle(x0, y + 1, max(x1 - 1, x0 + 3), y + max(rh - 1, 3), fill=color, outline="")
        c.create_text(w - 8, 10, anchor="e", fill=MUTED, font=("Segoe UI", 8),
                      text="Track %d (%s) - click to add / remove a note" % (i + 1, cfg.mode))
        c.create_line(0, 0, 0, h, fill="#ffffff", tags="rph", state="hidden")

    def roll_click(self, e):
        sec = self.current()
        if sec is None:
            return
        i = self.sel
        cfg = self.tracks[i]
        w, h = max(1, self.roll.winfo_width()), max(1, self.roll.winfo_height())
        kw = KEY_W + 24
        if e.x < kw:
            return
        total = sec.total_beats
        beat = (e.x - kw) / float(w - kw) * total
        step = 1.0 / sec.npb
        start = int(beat / step) * step
        if cfg.mode == "Drums":
            row = max(0, min(2, int((e.y - 2) / ((h - 4) / 3.0))))
            pitch = DRUM_ROWS[row]
            for n in sec.notes[i]:
                if n.pitch == pitch and abs(n.start - start) < step / 2:
                    sec.notes[i].remove(n)
                    return self.redraw()
            sec.notes[i].append(engine.Note(start, 0.1, pitch, 70))
        else:
            lo, hi = self.roll_range(i, sec)
            rh = (h - 4) / float(hi - lo + 1)
            pitch = max(lo, min(hi, hi - int((e.y - 2) / rh)))
            for n in sec.notes[i]:
                if n.pitch == pitch and n.start - 1e-6 <= beat < n.start + n.dur:
                    sec.notes[i].remove(n)
                    return self.redraw()
            sec.notes[i].append(engine.Note(start, step, pitch, 70))
            self.preview(i, pitch)
        self.redraw()

    # ---- velocity editor ------------------------------------------------------------
    def select_track(self, i):
        self.sel = i
        self.redraw()

    def vel_y(self, v):
        return 8 + (127 - v) / 126.0 * (VEL_H - 16)

    def vel_val(self, y):
        return int(max(1, min(127, round(127 - (y - 8) / float(VEL_H - 16) * 126))))

    def redraw_vel(self):
        c = self.vcanvas
        c.delete("all")
        w = c.winfo_width()
        sec = self.current()
        i = self.sel
        self.vel_title.config(text="Velocity  -  track %d (%s)" % (i + 1, self.tracks[i].mode))
        for v in (127, 96, 64, 32, 1):
            y = self.vel_y(v)
            c.create_line(KEY_W, y, w, y, fill="#2a2f45")
            c.create_text(KEY_W - 5, y, text=str(v), anchor="e", fill=MUTED, font=("Segoe UI", 7))
        if sec is not None:
            total = sec.total_beats
            for beat in range(0, total + 1, sec.bpb):
                x = self.xb(beat, total, w)
                c.create_line(x, 0, x, VEL_H, fill=GRID)
            color = COLORS[i]
            for n in sec.notes[i]:
                x = self.xb(n.start, total, w)
                y = self.vel_y(n.vel)
                c.create_line(x, VEL_H, x, y, fill=color)
                c.create_oval(x - 3, y - 3, x + 3, y + 3, fill=color, outline="")
        c.create_line(0, 0, 0, VEL_H, fill="#ffffff", tags="vph", state="hidden")

    def vel_press(self, e):
        sec = self.current()
        if sec is None:
            return
        w = max(1, self.vcanvas.winfo_width())
        total = sec.total_beats
        best, bd = None, 1e9
        for n in sec.notes[self.sel]:
            d = abs(self.xb(n.start, total, w) - e.x) * 3 + abs(self.vel_y(n.vel) - e.y)
            if d < bd:
                best, bd = n, d
        if best is not None and abs(self.xb(best.start, total, w) - e.x) <= 10:
            self.vdrag = best
            best.vel = self.vel_val(e.y)
            self.redraw_vel()

    def vel_drag(self, e):
        if self.vdrag is not None:
            self.vdrag.vel = self.vel_val(e.y)
            self.redraw_vel()

    def vel_release(self, e):
        if self.vdrag is not None:
            self.vdrag = None
            self.restart_if_playing()

    def _vel_notes(self):
        sec = self.current()
        return (sec, sec.notes[self.sel]) if sec is not None else (None, [])

    def vel_randomize(self):
        sec, notes = self._vel_notes()
        try:
            dev = max(0, min(64, int(self.vdev.get())))
        except (tk.TclError, ValueError):
            dev = 18
        for n in notes:
            n.vel = max(1, min(127, n.vel + random.randint(-dev, dev)))
        self.status.config(text="Randomized velocity of track %d (+/- %d)" % (self.sel + 1, dev))
        self.redraw_vel()
        self.restart_if_playing()

    def vel_ramp(self):
        sec, notes = self._vel_notes()
        if sec is None:
            return
        try:
            a, b = int(self.vr0.get()), int(self.vr1.get())
        except (tk.TclError, ValueError):
            return
        total = float(sec.total_beats)
        for n in notes:
            n.vel = max(1, min(127, int(round(a + (b - a) * n.start / total))))
        self.status.config(text="Ramp %d to %d applied to track %d" % (a, b, self.sel + 1))
        self.redraw_vel()
        self.restart_if_playing()

    def draw_timeline(self, w, top):
        c = self.canvas
        y0 = top + 18
        self.tl_x0, self.tl_w, self.tl_y0 = 6, max(10, w - 12), y0
        c.create_text(6, y0 - 12, text="FULL TRACK", anchor="w", fill=MUTED, font=("Segoe UI", 8, "bold"))
        if not self.full_parts:
            c.create_rectangle(6, y0, w - 6, y0 + TL_H, outline=GRID, fill=BG2)
            c.create_text(w / 2, y0 + TL_H / 2, fill=MUTED,
                          text="Pick a Platform and Length, then press  Build full track")
            return
        total = self.full_parts[-1][4]
        for label, kind, bars, a0, a1 in self.full_parts:
            x0 = 6 + a0 / total * self.tl_w
            x1 = 6 + a1 / total * self.tl_w
            c.create_rectangle(x0, y0, max(x1 - 1, x0 + 1), y0 + TL_H, fill=TL_COLORS.get(kind, DIM), outline="")
            if x1 - x0 > 46:
                c.create_text((x0 + x1) / 2, y0 + TL_H / 2, text=TL_SHORT.get(kind, kind),
                              fill="#10131c", font=("Segoe UI", 8, "bold"))
        c.create_text(6, y0 + TL_H + 9, text="0:00", anchor="w", fill=MUTED, font=("Segoe UI", 8))
        c.create_text(w - 6, y0 + TL_H + 9, text=self.clock(total), anchor="e", fill=MUTED, font=("Segoe UI", 8))

    # ---- editing on the canvas -----------------------------------------------------------
    def on_click(self, e):
        sec = self.current()
        if sec is None:
            return
        w = max(1, self.canvas.winfo_width())
        top = RULER + engine.NUM_TRACKS * LANE
        pw = max(1, w - KEY_W)
        if e.y >= top:
            if e.x < KEY_W:
                return
            bar = max(0, min(sec.bars - 1, int((e.x - KEY_W) / pw * sec.bars)))
            return self.chord_menu(bar, e)
        if e.y < RULER:
            return
        i = int((e.y - RULER) // LANE)
        if i >= engine.NUM_TRACKS:
            return
        if i != self.sel:
            self.sel = i
        if e.x < KEY_W:
            self.redraw()
            return
        cfg = self.tracks[i]
        beat = (e.x - KEY_W) / pw * sec.total_beats
        step = 1.0 / sec.npb
        start = int(beat / step) * step
        y_in = e.y - RULER - i * LANE
        if cfg.mode == "Drums":
            row = max(0, min(2, int((y_in - 3) / ((LANE - 6) / 3.0))))
            pitch = DRUM_ROWS[row]
            for n in sec.notes[i]:
                if n.pitch == pitch and abs(n.start - start) < step / 2:
                    sec.notes[i].remove(n)
                    self.redraw()
                    return
            sec.notes[i].append(engine.Note(start, 0.1, pitch, 70))
        else:
            lo, hi = self.lane_range(i, sec)
            rh = (LANE - 4) / float(hi - lo + 1)
            pitch = max(lo, min(hi, hi - int((y_in - 2) / rh)))
            for n in sec.notes[i]:
                if n.pitch == pitch and n.start - 1e-6 <= beat < n.start + n.dur:
                    sec.notes[i].remove(n)
                    self.redraw()
                    return
            sec.notes[i].append(engine.Note(start, step, pitch, 70))
            self.preview(i, pitch)
        self.redraw()

    def preview(self, i, pitch):
        if not self.midi.ok:
            return
        cfg = self.tracks[i]
        ch = engine.channel_of(i, cfg)
        self.midi.send(0xC0 | ch, cfg.program, 0)
        self.midi.send(0x90 | ch, pitch, 80)
        self.root.after(300, lambda: self.midi.send(0x80 | ch, pitch, 0))

    def chord_menu(self, bar, e):
        st = self.settings()
        menu = tk.Menu(self.root, tearoff=0)
        for d, c in enumerate(engine.diatonic_chords(st)):
            menu.add_command(label="%s    (%s)" % (engine.chord_label(st, c), engine.ROMAN[d]),
                             command=lambda c=c: self.set_chord(bar, c))
        menu.add_separator()
        anyc = tk.Menu(menu, tearoff=0)
        for absolute in range(12):
            pc = (absolute - st.key) % 12
            sub = tk.Menu(anyc, tearoff=0)
            for q in engine.QUALITIES:
                c = engine.Chord(pc, q)
                sub.add_command(label=engine.chord_label(st, c), command=lambda c=c: self.set_chord(bar, c))
            anyc.add_cascade(label=engine.CHORD_NAMES[absolute], menu=sub)
        menu.add_cascade(label="Any chord  (all notes and types)", menu=anyc)
        menu.add_command(label="Type a chord...", command=lambda: self.type_chord(bar))
        try:
            menu.tk_popup(e.x_root, e.y_root)
        finally:
            menu.grab_release()

    def type_chord(self, bar):
        text = simpledialog.askstring("Chord", "Type a chord, for example  Am   F#m7   Bbmaj7   G7:",
                                      parent=self.root)
        if not text:
            return
        c = engine.parse_chord(self.settings(), text)
        if c is None:
            self.status.config(text="Not a chord: " + text)
            return
        self.set_chord(bar, c)

    def set_chord(self, bar, chord):
        sec = self.current()
        if sec is None:
            return
        chords = list(sec.chords)
        chords[bar] = chord
        engine.set_chords(sec, self.settings(), self.tracks, chords)
        self.redraw()
        self.restart_if_playing()

    def apply_progression(self):
        sec = self.current()
        if sec is None:
            return
        st = self.settings()
        chords, bad = engine.parse_progression(st, self.prog_text.get())
        if bad:
            self.status.config(text="Not understood: " + " ".join(bad))
            return
        if not chords:
            return
        bars = sec.bars
        if len(chords) > bars:
            bars = next((b for b in (4, 8, 16, 32) if b >= len(chords)), 32)
            self.bars.set(bars)
            st = self.settings()
        self._use_chords(chords, bars, "Chords applied")

    def _use_chords(self, chords, bars, msg):
        sec = self.current()
        st = self.settings()
        cycled = [chords[i % len(chords)] for i in range(bars)]
        for i in range(engine.NUM_TRACKS):
            self.sync_track(i)
        was = self.is_playing() and not self.play_full
        self.sections[self.cur] = engine.generate_section(st, self.tracks, sec.seed, cycled)
        self.status.config(text=msg + (" (repeated to fill the bars)" if len(chords) < bars else ""))
        self.root.focus_set()
        self.redraw()
        if was:
            self.play()

    # ---- MIDI library (your own folder of MIDI files, e.g. Unison) -------------------------
    @staticmethod
    def _load_cfg():
        try:
            with open(CFG_PATH) as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _path_key(self, path):
        """Read 'C Ionian', 'Db Lydian' ... from the folder names. Returns (key index, scale) or None."""
        pcs = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "F": 5, "F#": 6, "Gb": 6,
               "G": 7, "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11}
        for part in reversed(path.replace("\\", "/").split("/")):
            m = re.search(r"- ([A-G][#b]?) ([A-Za-z ]+)", part)
            if m and m.group(1) in pcs:
                name = m.group(2).lower()
                if "pentatonic" in name:
                    sc = "Pentatonic Minor" if "minor" in name else "Pentatonic Major"
                elif "dorian" in name:
                    sc = "Dorian"
                elif "lydian" in name and "dominant" not in name:
                    sc = "Lydian"
                elif any(k in name for k in ("minor", "aeolian", "phrygian", "locrian")):
                    sc = "Minor"
                else:
                    sc = "Major"
                return pcs[m.group(1)], sc
        return None

    def open_library(self):
        win = tk.Toplevel(self.root)
        win.title("MIDI Library")
        win.geometry("820x600")
        win.configure(bg=PANEL)
        cfg = self._load_cfg()
        root_var = tk.StringVar(value=cfg.get("library", ""))
        top = tk.Frame(win, bg=PANEL)
        top.pack(fill="x", padx=8, pady=6)
        tk.Label(top, text="Folder:", bg=PANEL, fg=FG).pack(side="left")
        tk.Label(top, textvariable=root_var, bg=PANEL, fg=MUTED, anchor="w").pack(side="left", fill="x", expand=True, padx=6)
        srow = tk.Frame(win, bg=PANEL)
        srow.pack(fill="x", padx=8)
        tk.Label(srow, text="Search:", bg=PANEL, fg=FG).pack(side="left")
        q = tk.StringVar()
        ttk.Entry(srow, textvariable=q, width=40).pack(side="left", padx=6)
        tk.Label(srow, text="e.g.  Db Lydian Prog 03", bg=PANEL, fg=MUTED).pack(side="left")
        tree = ttk.Treeview(win, show="tree", selectmode="browse")
        tree.pack(fill="both", expand=True, padx=8, pady=6)
        info = tk.Label(win, text="", bg=PANEL, fg=MUTED, anchor="w")
        info.pack(fill="x", padx=8)
        paths = {}
        allfiles = []

        def add_dir(parent, d):
            try:
                names = sorted(os.listdir(d))
            except OSError:
                return
            for nm in names:
                full = os.path.join(d, nm)
                if os.path.isdir(full):
                    iid = tree.insert(parent, "end", text="[+] " + nm, open=False)
                    paths[iid] = full
                    tree.insert(iid, "end", text="...")
                elif nm.lower().endswith((".mid", ".midi")):
                    iid = tree.insert(parent, "end", text=nm)
                    paths[iid] = full

        def on_open(_e=None):
            iid = tree.focus()
            kids = tree.get_children(iid)
            if len(kids) == 1 and tree.item(kids[0], "text") == "...":
                tree.delete(kids[0])
                add_dir(iid, paths[iid])

        tree.bind("<<TreeviewOpen>>", on_open)

        def load_root():
            tree.delete(*tree.get_children())
            paths.clear()
            allfiles[:] = []
            r = root_var.get()
            if r and os.path.isdir(r):
                add_dir("", r)
                for dp, _dn, fn in os.walk(r):
                    for f in fn:
                        if f.lower().endswith((".mid", ".midi")):
                            allfiles.append(os.path.join(dp, f))
                info.config(text="%d MIDI files found" % len(allfiles))
            else:
                info.config(text="Press 'Choose folder...' and pick the folder that holds your MIDI files.")

        def choose():
            d = filedialog.askdirectory(title="Choose your MIDI library folder", parent=win)
            if d:
                root_var.set(d)
                cfg["library"] = d
                try:
                    with open(CFG_PATH, "w") as f:
                        json.dump(cfg, f)
                except OSError:
                    pass
                load_root()

        ttk.Button(top, text="Choose folder...", command=choose).pack(side="right")

        def do_search(*_a):
            text = q.get().lower().split()
            if not text:
                return load_root()
            tree.delete(*tree.get_children())
            paths.clear()
            hits = [f for f in allfiles if all(t in f.lower() for t in text)]
            for f in hits[:400]:
                iid = tree.insert("", "end", text=os.path.basename(f) + "    (" + os.path.basename(os.path.dirname(os.path.dirname(f))) + ")")
                paths[iid] = f
            info.config(text="%d match(es)%s" % (len(hits), " - showing the first 400" if len(hits) > 400 else ""))

        q.trace_add("write", do_search)

        def selected():
            iid = tree.focus()
            f = paths.get(iid)
            if not f or not os.path.isfile(f):
                info.config(text="Select a .mid file first.")
                return None
            return f

        def as_chords():
            f = selected()
            if f:
                self.library_chords(f)

        def as_notes():
            f = selected()
            if f:
                self.library_notes(f)

        brow = tk.Frame(win, bg=PANEL)
        brow.pack(fill="x", padx=8, pady=8)
        ttk.Button(brow, text="Use as chords", command=as_chords).pack(side="left")
        ttk.Button(brow, text="Load notes into selected track", command=as_notes).pack(side="left", padx=8)
        ttk.Button(brow, text="Close", command=win.destroy).pack(side="right")
        tk.Label(win, text="Chord Progressions -> 'Use as chords'.   Melodies / Mono / Poly -> 'Load notes into selected track'.   "
                           "Individual Chords -> 'Use as chords' adds that chord to the progression box.",
                 bg=PANEL, fg=MUTED, wraplength=790, justify="left").pack(fill="x", padx=8, pady=(0, 8))
        tree.bind("<Double-1>", lambda e: (as_chords() if "chord" in (paths.get(tree.focus()) or "").lower() else as_notes())
                  if paths.get(tree.focus()) and os.path.isfile(paths[tree.focus()]) else None)
        load_root()

    def library_chords(self, path):
        if self.current() is None:
            return
        try:
            with open(path, "rb") as f:
                r = engine.import_midi_chords(f.read())
        except Exception as ex:
            messagebox.showerror("MIDI Library", "Could not read this file.\n\n%s" % ex)
            return
        pk = self._path_key(path)
        key, scale = pk if pk else (r["key"], r["scale"])
        if "individual chords" in path.lower().replace("\\", "/"):
            root, q = r["chords"][0]
            self.key.set(engine.NOTE_NAMES[key])
            self.scale.set(scale)
            st = self.settings()
            label = engine.chord_label(st, engine.Chord((root - key) % 12, q))
            self.prog_text.set((self.prog_text.get().strip() + "  " + label).strip())
            self.status.config(text="Added %s to the progression box - press Apply chords" % label)
            return
        self.key.set(engine.NOTE_NAMES[key])
        self.scale.set(scale)
        self.cur_progs = None
        if r["bpb"] in (3, 4):
            self.bpb.set(r["bpb"])
        n = len(r["chords"])
        bars = next((b for b in (4, 8, 16, 32) if b >= n), 32)
        self.bars.set(bars)
        chords = [engine.Chord((root - key) % 12, q) for root, q in r["chords"]]
        self._use_chords(chords, bars, "Library: %d chords from %s" % (n, os.path.basename(path)))

    def library_notes(self, path):
        sec = self.current()
        if sec is None:
            return
        try:
            with open(path, "rb") as f:
                m = engine.read_midi_notes(f.read())
        except Exception as ex:
            messagebox.showerror("MIDI Library", "Could not read this file.\n\n%s" % ex)
            return
        pk = self._path_key(path)
        if pk and (pk[0] != engine.NOTE_NAMES.index(self.key.get()) or pk[1] != self.scale.get()):
            self.key.set(engine.NOTE_NAMES[pk[0]])
            self.scale.set(pk[1])
            self.cur_progs = None
            for i in range(engine.NUM_TRACKS):
                self.sync_track(i)
            sec = self.sections[self.cur] = engine.regenerate(sec, self.settings(), self.tracks)
        t0 = min(n[0] for n in m["notes"])
        total = sec.total_beats
        new = []
        for s_, d_, p_, v_ in m["notes"]:
            st_ = s_ - t0
            if st_ < total - 1e-6:
                new.append(engine.Note(st_, min(d_, total - st_), p_, v_))
        sec.notes[self.sel] = new
        self.status.config(text="Loaded %d notes from %s into track %d" % (len(new), os.path.basename(path), self.sel + 1))
        self.redraw()
        self.restart_if_playing()

    def import_midi(self):
        if self.current() is None:
            return
        path = filedialog.askopenfilename(title="Choose a MIDI file with chords",
                                          filetypes=[("MIDI files", "*.mid *.midi"), ("All files", "*.*")])
        if not path:
            return
        try:
            with open(path, "rb") as f:
                r = engine.import_midi_chords(f.read())
        except Exception as ex:
            messagebox.showerror("Import MIDI chords", "Could not read this file.\n\n%s" % ex)
            return
        self.key.set(engine.NOTE_NAMES[r["key"]])
        self.scale.set(r["scale"])
        self.cur_progs = None
        if r["bpb"] in (3, 4):
            self.bpb.set(r["bpb"])
        n = len(r["chords"])
        bars = next((b for b in (4, 8, 16, 32) if b >= n), 32)
        self.bars.set(bars)
        chords = [engine.Chord((root - r["key"]) % 12, q) for root, q in r["chords"]]
        self._use_chords(chords, bars, "Imported %d chords from %s  (key %s %s, file tempo %d BPM)" % (
            n, path.replace("\\", "/").split("/")[-1], self.key.get(), r["scale"], round(r["tempo"])))

    def on_close(self):
        self.stop()
        self.midi.close()
        self.root.destroy()


if __name__ == "__main__":
    tk_root = tk.Tk()
    App(tk_root)
    tk_root.mainloop()
