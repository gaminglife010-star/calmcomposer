"""CalmComposer v4 - a free MIDI idea generator for calm piano,
piano + nature and relaxing lofi.

7 tracks, sections A-F, clickable chords, live preview (Windows built-in
synth) and MIDI export for your DAW.
"""
import copy
import dataclasses
import json
import os
import random
import re
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import chordtree
import engine

BG = "#0d0d0d"
BG2 = "#131313"
PANEL = "#171717"
FIELD = "#242424"
FG = "#e8e8e8"
MUTED = "#808080"
GRID = "#2a2a2a"
SEL = "#2680e8"
COLORS = ["#8ab4f8", "#f4a8c0", "#9ece6a", "#bb9af7", "#7dcfff", "#e0af68", "#f7768e"]
DIM = "#454545"

RULER = 22
LANE = 52
KEY_W = 40
VEL_H = 84
CFG_PATH = os.path.join(os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__)),
                        "calmcomposer_library.txt")   # saved next to the program, not in your user profile
CHORD_H = 34
TL_CH = 70
TL_COLORS = {"Dev": "#2f86e0", "C": "#2a78d6", "Peak": "#3d9bff", "Release": "#2b7fdc", "Break": "#164a85",
             "Reprise": "#2680e8", "Intro": "#1b5aa8", "A": "#2680e8", "A2": "#3a90f0", "B": "#1f6fcf", "B2": "#2f86e0", "Outro": "#174a8a"}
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
            try:
                self.winmm.timeBeginPeriod(1)
                self.timer_set = True
            except Exception:
                self.timer_set = False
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
            self.send(0xB0 | ch, 64, 0)
            self.send(0xB0 | ch, 123, 0)
            self.send(0xB0 | ch, 120, 0)

    def close(self):
        if self.ok:
            self.silence()
            self.winmm.midiOutClose(self.h)
            try:
                if getattr(self, "timer_set", False):
                    self.winmm.timeEndPeriod(1)
            except Exception:
                pass
            self.ok = False


def undoable(fn):
    def wrapper(self, *a, **k):
        self.push_undo()
        return fn(self, *a, **k)
    wrapper.__name__ = fn.__name__
    return wrapper


def _ui_cfg_path():
    return os.path.join(os.path.expanduser("~"), ".calmcomposer_ui.json")


def load_ui_mode():
    try:
        with open(_ui_cfg_path(), "r", encoding="utf-8") as f:
            return json.load(f).get("mode", "simple")
    except Exception:
        return "simple"


def save_ui_mode(mode):
    try:
        with open(_ui_cfg_path(), "w", encoding="utf-8") as f:
            json.dump({"mode": mode}, f)
    except Exception:
        pass


class Tip:
    """Small hover help: a short plain-words explanation next to the mouse."""
    def __init__(self, widget, text):
        self.w, self.text, self.tw, self.job = widget, text, None, None
        widget.bind("<Enter>", self._enter, add="+")
        widget.bind("<Leave>", self._leave, add="+")
        widget.bind("<ButtonPress>", self._leave, add="+")

    def _enter(self, e=None):
        self._leave()
        self.job = self.w.after(550, self._show)

    def _leave(self, e=None):
        if self.job:
            try:
                self.w.after_cancel(self.job)
            except Exception:
                pass
            self.job = None
        if self.tw:
            try:
                self.tw.destroy()
            except Exception:
                pass
            self.tw = None

    def _show(self):
        self.job = None
        try:
            tw = tk.Toplevel(self.w)
            tw.wm_overrideredirect(True)
            tw.wm_geometry("+%d+%d" % (self.w.winfo_pointerx() + 14, self.w.winfo_pointery() + 18))
            tk.Label(tw, text=self.text, bg="#2b3040", fg="#e8ecf5", justify="left", wraplength=320,
                     relief="solid", bd=1, padx=8, pady=5, font=("Segoe UI", 9)).pack()
            self.tw = tw
        except Exception:
            self.tw = None


def tip(widget, text):
    if widget is not None and text:
        Tip(widget, text)
    return widget


class App:
    def __init__(self, root):
        self.root = root
        root.title("CalmComposer")
        try:
            base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
            ico = os.path.join(base, "calmcomposer.ico")
            if sys.platform.startswith("win") and os.path.exists(ico):
                root.iconbitmap(ico)
        except Exception:
            pass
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
        root.after(400, self.redraw)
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
        s.configure("Go.TButton", font=("Segoe UI", 14, "bold"), padding=8,
                    background="#2680e8", foreground="#ffffff")
        s.map("Go.TButton", background=[("active", "#3a90f5")])
        s.configure("Small.TButton", padding=1)
        s.configure("TLabelframe", background=PANEL, bordercolor=GRID, relief="solid")
        s.configure("TLabelframe.Label", background=PANEL, foreground="#6fb0ff", font=("Segoe UI", 9, "bold"))
        s.configure("TCombobox", fieldbackground=FIELD, background=FIELD, foreground=FG,
                    arrowcolor=FG, selectbackground=FIELD, selectforeground=FG)
        s.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", FG)],
              selectbackground=[("readonly", FIELD)], selectforeground=[("readonly", FG)])
        s.configure("TSpinbox", fieldbackground=FIELD, foreground=FG, arrowcolor=FG)
        s.configure("TEntry", fieldbackground=FIELD, foreground=FG)
        s.configure("Treeview", background=FIELD, fieldbackground=FIELD, foreground=FG, rowheight=22, borderwidth=0)
        s.map("Treeview", background=[("selected", SEL)], foreground=[("selected", "#ffffff")])
        s.configure("Horizontal.TScale", background=PANEL, troughcolor=FIELD)
        s.configure("TNotebook", background=PANEL, borderwidth=0)
        s.configure("TNotebook.Tab", background=FIELD, foreground=FG, padding=(12, 4))
        s.map("TNotebook.Tab", background=[("selected", SEL)], foreground=[("selected", "#ffffff")])
        self.root.option_add("*TCombobox*Listbox.background", FIELD)
        self.root.option_add("*TCombobox*Listbox.foreground", FG)
        self.root.option_add("*TCombobox*Listbox.selectBackground", SEL)

    def _vars(self):
        self.adv = tk.IntVar(value=1 if load_ui_mode() == "advanced" else 0)
        self._adv_items = []      # (widget, pack options): shown only in Advanced
        self._simple_items = []   # shown only in Simple
        self.preset = tk.StringVar(value="Calm Piano")
        self.mood = tk.StringVar(value="")
        self.layers = tk.StringVar(value="Preset")
        self.structure = tk.StringVar(value="Story")
        self.plan_text = tk.StringVar(value="")
        self.auto_on = tk.BooleanVar(value=False)
        self.auto_flavour = tk.StringVar(value="Family")
        self.auto_mixed = tk.BooleanVar(value=False)
        self.auto_full = tk.BooleanVar(value=False)
        self.notes_mode = tk.StringVar(value="Normal")
        self.variety = tk.StringVar(value="Medium")
        self.pedal_on = tk.BooleanVar(value=True)
        self.expr_on = tk.BooleanVar(value=True)
        self.platform = tk.StringVar(value="")
        self.length = tk.StringVar(value="3 min")
        self.full = None
        self.full_parts = []
        self.full_bpm = 0
        self.play_full = False
        self.active = "Calm Piano"
        self.sel = 0
        self.flow_profile = None
        self.vel_shift = 0
        self.preset_bpm = 62
        self.preset_mutes = [False] * engine.NUM_TRACKS
        self.undo, self.redo = [], []
        self.tl_z, self.tl_off = 1.0, 0.0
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
        self.style = tk.DoubleVar(value=0.8)
        self.mstyle = tk.StringVar(value="Off (generator)")
        self.arp_style = tk.StringVar(value="Off (generator)")
        self.flow_style = tk.StringVar(value="Off (generator)")
        self.bass_style = tk.StringVar(value="Off (generator)")
        self.riff = tk.StringVar(value="Off")
        self.motion_feel = tk.StringVar(value="Adagio")
        self.motion_no = tk.StringVar(value="1")
        self.motif_text = tk.StringVar(value="")
        self.motif_bars = tk.StringVar(value="")
        self.seed = tk.StringVar(value="1")
        self.lock = tk.BooleanVar(value=False)
        self.loop = tk.BooleanVar(value=True)
        self.song_mode = tk.BooleanVar(value=False)
        self.sec_var = tk.IntVar(value=0)
        self.main_vol = tk.IntVar(value=100)
        self.tv = []
        for _ in range(engine.NUM_TRACKS):
            self.tv.append(dict(
                mode=tk.StringVar(value="Melody"), inst=tk.StringVar(value="Acoustic Piano"),
                oct=tk.IntVar(value=3), vol=tk.IntVar(value=100), pan=tk.IntVar(value=64),
                mute=tk.BooleanVar(value=False), solo=tk.BooleanVar(value=False)))

    # ---- layout ----------------------------------------------------------------
    def _build(self):
        root = self.root

        # transport bar (Suno style)
        tb = tk.Frame(root, bg=BG)
        tb.pack(side="top", fill="x", padx=10, pady=(8, 2))
        tb.columnconfigure(0, weight=1, uniform="t")
        tb.columnconfigure(1, weight=0)
        tb.columnconfigure(2, weight=1, uniform="t")

        def pill(parent):
            return tk.Frame(parent, bg=FIELD, highlightthickness=0)

        def tbtn(parent, text, cmd, width=3, fg=FG, **kw):
            return tk.Button(parent, text=text, command=cmd, width=width, bg=FIELD, fg=fg, relief="flat",
                             activebackground=SEL, activeforeground="#ffffff", bd=0, highlightthickness=0,
                             font=("Segoe UI", 12), **kw)

        lf = tk.Frame(tb, bg=BG)
        lf.grid(row=0, column=0, sticky="w")
        lg = tk.Canvas(lf, width=30, height=30, bg=BG, highlightthickness=0)
        lg.pack(side="left", padx=(0, 8))
        lg.create_oval(3, 2, 22, 21, fill="#aad0ff", outline="")
        lg.create_oval(9, 0, 27, 18, fill=BG, outline="")
        for k, (h, x) in enumerate([(5, 4), (9, 9), (13, 14), (9, 19), (5, 24)]):
            lg.create_rectangle(x, 24 - h // 2 - 2, x + 3, 24 + h // 2 - 2, fill=SEL, outline="")
        tk.Label(lf, text="CalmComposer", bg=BG, fg="#ffffff", font=("Segoe UI", 15, "bold")).pack(side="left", padx=(0, 14))
        up = pill(lf)
        up.pack(side="left")
        tbtn(up, "\u21b6", self.do_undo).pack(side="left", padx=2, pady=3)
        tbtn(up, "\u21b7", self.do_redo).pack(side="left", padx=2, pady=3)

        cf_ = pill(tb)
        cf_.grid(row=0, column=1)
        tbtn(cf_, "\u25c0\u25c0", self.rewind, width=4).pack(side="left", padx=(8, 2), pady=4)
        tbtn(cf_, "\u25a0", self.stop).pack(side="left", padx=2, pady=4)
        tbtn(cf_, "\u25b6", self.toggle_play, fg="#6ab0ff").pack(side="left", padx=2, pady=4)
        tk.Checkbutton(cf_, text="\u21bb", variable=self.loop, indicatoron=False, width=3, bg=FIELD, fg=FG,
                       selectcolor=SEL, activebackground=SEL, relief="flat", bd=0, highlightthickness=0,
                       font=("Segoe UI", 12)).pack(side="left", padx=(2, 8), pady=4)
        self.pos_label = tk.Label(cf_, text="001.1   0:00", bg=FIELD, fg=FG, font=("Consolas", 11), width=14)
        self.pos_label.pack(side="left", padx=(0, 10))

        rf = tk.Frame(tb, bg=BG)
        rf.grid(row=0, column=2, sticky="e")
        seg = pill(rf)
        seg.pack(side="left", padx=(0, 8))
        for txt_, val_, tt_ in (("Simple", 0, "Simple: only what you need to make a song. Hidden controls keep their settings."),
                                ("Advanced", 1, "Advanced: every control (patterns, custom plan, auto chords, more sliders).")):
            rb_ = tk.Radiobutton(seg, text=txt_, variable=self.adv, value=val_, indicatoron=False, command=self.apply_mode,
                                 bg=FIELD, fg=FG, selectcolor=SEL, activebackground=SEL, activeforeground="#ffffff",
                                 relief="flat", bd=0, highlightthickness=0, font=("Segoe UI", 10), padx=10, pady=5)
            rb_.pack(side="left", padx=1, pady=2)
            tip(rb_, tt_)
        chips = pill(rf)
        chips.pack(side="left", padx=(0, 8))
        self.chip_bpm = tk.Label(chips, bg=FIELD, fg=FG, font=("Consolas", 10))
        self.chip_sig = tk.Label(chips, bg=FIELD, fg=FG, font=("Consolas", 10))
        self.chip_key = tk.Label(chips, bg=FIELD, fg=FG, font=("Consolas", 10))
        for lab in (self.chip_bpm, self.chip_sig, self.chip_key):
            lab.pack(side="left", padx=9, pady=7)
        mb = tk.Menubutton(rf, text="Export  \u25be", bg=FIELD, fg=FG, relief="flat", bd=0, activebackground=SEL,
                           activeforeground="#ffffff", font=("Segoe UI", 10), padx=12, pady=6, highlightthickness=0)
        menu = tk.Menu(mb, tearoff=0, bg=FIELD, fg=FG, activebackground=SEL, activeforeground="#ffffff")
        menu.add_command(label="This section (MIDI)", command=lambda: self.export(False))
        menu.add_command(label="Whole song A-F (MIDI)", command=lambda: self.export(True))
        menu.add_command(label="Full track (MIDI)", command=self.export_full)
        menu.add_command(label="Each track as its own MIDI file (stems)...", command=self.export_stems)
        menu.add_separator()
        menu.add_checkbutton(label="Sustain pedal for piano tracks", variable=self.pedal_on)
        menu.add_checkbutton(label="Expression swells for pad / strings (full track)", variable=self.expr_on)
        mb.config(menu=menu)
        mb.pack(side="left", padx=(0, 8))
        pj = tk.Menubutton(rf, text="Project  \u25be", bg=FIELD, fg=FG, relief="flat", bd=0, activebackground=SEL,
                           activeforeground="#ffffff", font=("Segoe UI", 10), padx=12, pady=6, highlightthickness=0)
        pmenu2 = tk.Menu(pj, tearoff=0, bg=FIELD, fg=FG, activebackground=SEL, activeforeground="#ffffff")
        pmenu2.add_command(label="Save project...", command=self.save_project)
        pmenu2.add_command(label="Open project...", command=self.open_project)
        pmenu2.add_separator()
        pmenu2.add_command(label="Quality check (this section)", command=self.quality_check)
        pmenu2.add_command(label="Add current seed to Favourites", command=self.fav_add)
        pmenu2.add_command(label="Favourites...", command=self.fav_open)
        pmenu2.add_separator()
        pmenu2.add_command(label="Save learned style...", command=self.style_save)
        pmenu2.add_command(label="Load style...", command=self.style_load)
        pj.config(menu=pmenu2)
        pj.pack(side="left", padx=(0, 8))
        tk.Button(rf, text="Library", command=self.open_library, bg=FIELD, fg=FG, relief="flat", bd=0,
                  activebackground=SEL, activeforeground="#ffffff", font=("Segoe UI", 10), padx=12, pady=6,
                  highlightthickness=0).pack(side="left")

        # style / mood / section bar
        top = ttk.Frame(root, padding=(10, 8))
        top.pack(side="top", fill="x")
        styles = [n for n, p in engine.PRESETS.items() if not p.get("mood") and not p.get("platform")]
        platforms = [n for n, p in engine.PRESETS.items() if p.get("platform")]
        moods = [n for n, p in engine.PRESETS.items() if p.get("mood")]
        ttk.Label(top, text="Preset").pack(side="left")
        pm = tk.Menubutton(top, textvariable=self.preset, bg=FIELD, fg=FG, activebackground=SEL,
                           activeforeground="#ffffff", relief="flat", bd=0, padx=12, pady=5,
                           width=30, anchor="w", indicatoron=True, highlightthickness=0)
        pmenu = tk.Menu(pm, tearoff=0, bg=FIELD, fg=FG, activebackground=SEL, activeforeground="#ffffff", bd=0)
        groups = [("Piano styles", [n for n in styles if not n.startswith("Flow ")]),
                  ("Reference styles (from your MIDI)", [n for n in styles if n.startswith("Flow ")]),
                  ("Moods", moods),
                  ("Release targets (Spotify / YouTube...)", platforms)]
        for gname, names in groups:
            if not names:
                continue
            sub = tk.Menu(pmenu, tearoff=0, bg=FIELD, fg=FG, activebackground=SEL,
                          activeforeground="#ffffff", bd=0)
            for n in names:
                sub.add_command(label=n, command=lambda n=n: self.pick_preset(n))
            pmenu.add_cascade(label=gname, menu=sub)
        pm.config(menu=pmenu)
        pm.pack(side="left", padx=(6, 18))
        ttk.Label(top, text="Section").pack(side="left", padx=(0, 6))
        for i, letter in enumerate("ABCDEF"):
            tk.Radiobutton(top, text=letter, variable=self.sec_var, value=i, indicatoron=False,
                           width=3, command=self.on_section, bg=FIELD, fg=FG, selectcolor=SEL,
                           activebackground=SEL, activeforeground=FG, relief="flat",
                           highlightthickness=0).pack(side="left", padx=1)
        tip(ttk.Checkbutton(top, text="Song mode (play A to F)", variable=self.song_mode), "Plays the sections A, B, C... one after the other instead of only the one you are on.").pack(side="left", padx=(14, 0))
        adv_hdr = ttk.Frame(top)
        adv_hdr.pack(side="left")
        self._adv_items.append((adv_hdr, dict(side="left")))
        ttk.Label(adv_hdr, text="Layers").pack(side="left", padx=(20, 4))
        lc = ttk.Combobox(adv_hdr, textvariable=self.layers, values=["Preset", "Full", "Minimal"], state="readonly", width=8)
        lc.pack(side="left")
        lc.bind("<<ComboboxSelected>>", lambda e: self.apply_layers())
        tip(lc, "How many tracks play. Preset = what the preset chose. Full = all tracks. Minimal = only the main ones.")
        ttk.Label(adv_hdr, text="Notes").pack(side="left", padx=(16, 4))
        nc = ttk.Combobox(adv_hdr, textvariable=self.notes_mode, values=["Normal", "Clean"], state="readonly", width=7)
        nc.pack(side="left")
        nc.bind("<<ComboboxSelected>>", lambda e: self.on_notes_mode())
        tip(nc, "Clean = fewer, tidier notes that do not overlap. Normal = the full generated notes.")
        ttk.Label(adv_hdr, text="Variety").pack(side="left", padx=(16, 4))
        vc = ttk.Combobox(adv_hdr, textvariable=self.variety, values=["Off", "Low", "Medium", "High"], state="readonly",
                          width=7)
        vc.pack(side="left")
        tip(vc, "How much GO changes the key, speed and chords each time. Off = keeps your settings.")

        # full song row
        top2 = ttk.Frame(root, padding=(10, 0, 10, 6))
        top2.pack(side="top", fill="x")
        ttk.Label(top2, text="Full song", font=("Segoe UI", 9, "bold")).pack(side="left", padx=(0, 10))
        ttk.Label(top2, text="Length").pack(side="left", padx=(0, 4))
        lenc = ttk.Combobox(top2, textvariable=self.length, values=["3 min", "5 min", "7 min", "10 min", "30 min", "60 min", "120 min"],
                            state="readonly", width=8)
        lenc.pack(side="left")
        tip(lenc, "How long the full track should be. A custom plan (Advanced) overrides this.")
        tip(ttk.Button(top2, text="Build full track", command=self.build_full), "Builds the whole song (intro, main parts, ending) from the section you are on.").pack(side="left", padx=(12, 4))
        tip(ttk.Button(top2, text="Play / Stop full", command=self.toggle_full), "Listen to the full track you built.").pack(side="left", padx=4)
        tip(ttk.Button(top2, text="Timeline", command=self.toggle_tl), "Shows or hides the map of the full track (parts and where they are).").pack(side="left", padx=4)
        self.full_info = tk.Label(top2, text="", bg=PANEL, fg=MUTED, anchor="w")
        self.full_info.pack(side="left", padx=10)

        # advanced song options
        top3 = ttk.Frame(root, padding=(10, 0, 10, 6))
        top3.pack(side="top", fill="x")
        self._adv_items.append((top3, dict(side="top", fill="x", after=top2)))
        ttk.Label(top3, text="Structure").pack(side="left", padx=(0, 4))
        stc = ttk.Combobox(top3, textvariable=self.structure, values=["Story", "Auto"], state="readonly", width=6)
        stc.pack(side="left")
        tip(stc, "Story = intro, build-up, peak, calm ending (best for relaxing music). Auto = repeats the parts in a simple pattern.")
        ttk.Label(top3, text="Custom plan").pack(side="left", padx=(14, 4))
        pe = ttk.Entry(top3, textvariable=self.plan_text, width=34)
        pe.pack(side="left")
        pe.bind("<Return>", lambda e: self.build_full())
        tip(pe, "Type your own layout, e.g.  Intro 8, A 16, B 16, A 16, Outro 4  then press Build full track. Empty = use Length and Structure.")
        tip(ttk.Button(top3, text="?", width=2, command=self.plan_tips), "Help for the custom plan.").pack(side="left", padx=(4, 10))
        tip(ttk.Checkbutton(top3, text="Auto chords", variable=self.auto_on, command=self.auto_changed),
            "ON: the app writes the chords of every part by itself. OFF: it uses the chords you typed or made.").pack(side="left", padx=(0, 6))
        self.auto_combo = ttk.Combobox(top3, textvariable=self.auto_flavour, values=engine.AUTO_FLAVOURS,
                                       state="readonly", width=14)
        self.auto_combo.pack(side="left")
        self.auto_combo.bind("<<ComboboxSelected>>", lambda e: self.auto_changed())
        tip(self.auto_combo, "Family = simple triads. Circle of fifths = smooth movement. 7th = warm. 9th = dreamy.")
        tip(ttk.Checkbutton(top3, text="Mixed flavours", variable=self.auto_mixed, command=self.auto_changed),
            "Each part gets its own flavour (ignores the box on the left).").pack(side="left", padx=(10, 0))
        tip(ttk.Checkbutton(top3, text="Apply to Build full track", variable=self.auto_full, command=self.auto_changed),
            "Also use Auto chords when the Custom plan box is empty.").pack(side="left", padx=(10, 0))

        # bottom panel (packed before the middle so it is never cut off)
        sbar = tk.Frame(root, bg=BG2)
        sbar.pack(side="bottom", fill="x")
        self.status = tk.Label(sbar, text="Ready", bg=BG2, fg=MUTED, anchor="w", padx=12, pady=3)
        self.status.pack(side="left", fill="x", expand=True)
        bot = ttk.Frame(root, padding=(10, 6))
        bot.pack(side="bottom", fill="x")
        ctl = ttk.Frame(bot)
        ctl.pack(side="left", fill="x", expand=True)
        btns = ttk.Frame(bot)
        btns.pack(side="right", padx=(10, 0))

        def inl(parent, label, make, padx=(0, 12), tt=None):
            f = ttk.Frame(parent)
            lb = ttk.Label(f, text=label)
            lb.pack(side="left", padx=(0, 4))
            w = make(f)
            w.pack(side="left")
            f.pack(side="left", padx=padx)
            if tt:
                tip(lb, tt)
                tip(w, tt)
            return w

        def combo(var, values, width, handler):
            def make(f):
                c = ttk.Combobox(f, textvariable=var, values=values, state="readonly", width=width)
                c.bind("<<ComboboxSelected>>", lambda e: handler())
                return c
            return make

        def slider(var):
            def make(f):
                sc = ttk.Scale(f, from_=0, to=1, variable=var, length=120)
                sc.bind("<ButtonRelease-1>", lambda e: self.regen_same())
                return sc
            return make

        r1 = ttk.Frame(ctl)
        r1.pack(anchor="w", fill="x")
        inl(r1, "Key", combo(self.key, engine.NOTE_NAMES, 4, self.regen_same), tt="The home note of the music.")
        inl(r1, "Scale", combo(self.scale, list(engine.SCALES), 16, self.on_scale), tt="The mood: major = bright, minor = sad, pentatonic = simple and calm.")
        sp = inl(r1, "BPM", lambda f: ttk.Spinbox(f, from_=40, to=160, textvariable=self.bpm,
                                                  width=5, command=self.restart_if_playing), tt="Speed. Relaxing music is often 55 to 80.")
        sp.bind("<Return>", lambda e: self.restart_if_playing())
        inl(r1, "Bars", combo(self.bars, [4, 8, 16, 32], 4, self.regen_same), tt="How long one section is (in bars).")
        inl(r1, "Chords", combo(self.ext, ["Triads", "7th chords", "Rich 9ths"], 10, self.regen_same), tt="Triads = simple. 7th = warm. Rich 9ths = dreamy.")
        adv1 = ttk.Frame(r1)
        adv1.pack(side="left")
        self._adv_items.append((adv1, dict(side="left")))
        inl(adv1, "Beats/bar", combo(self.bpb, [3, 4, 5, 6], 4, self.regen_same), tt="4 = normal. 3 = waltz feel.")
        inl(adv1, "Notes/beat", combo(self.npb, [1, 2, 3, 4], 4, self.regen_same), tt="How many small steps in each beat (more = busier).")

        r2 = ttk.Frame(ctl)
        r2.pack(anchor="w", pady=(6, 0), fill="x")
        inl(r2, "Complexity", slider(self.cx), tt="Low = few simple notes. High = more notes and movement.")
        inl(r2, "Humanize", slider(self.human), tt="Makes timing and loudness a little uneven, like a real player.")
        adv2 = ttk.Frame(r2)
        adv2.pack(side="left")
        self._adv_items.append((adv2, dict(side="left")))
        inl(adv2, "Population", slider(self.pop), tt="How full the arrangement is: how many tracks are active.")
        inl(adv2, "Swing", slider(self.swing), tt="Pushes every second note late for a lazy, rolling feel.")
        inl(adv2, "Style", slider(self.style), tt="How strongly the chosen pattern styles shape the notes.")

        def seed_box(f):
            box = ttk.Frame(f)
            ttk.Entry(box, textvariable=self.seed, width=9).pack(side="left")
            ttk.Checkbutton(box, text="Lock", variable=self.lock).pack(side="left", padx=4)
            return box
        inl(adv2, "Seed", seed_box, tt="The number behind the random choices. Lock it to keep the same idea while you change settings.")

        r3 = ttk.Frame(ctl)
        r3.pack(anchor="w", pady=(6, 0), fill="x")
        ttk.Label(r3, text="Chord progression").pack(side="left", padx=(0, 6))
        self.prog_text = tk.StringVar()
        self.prog_entry = ttk.Entry(r3, textvariable=self.prog_text, width=36)
        self.prog_entry.pack(side="left")
        self.prog_entry.bind("<Return>", lambda e: self.apply_progression())
        tip(self.prog_entry, "Type your own chords, e.g.  Am F C G  then press Apply chords.")
        tip(ttk.Button(r3, text="Apply chords", command=self.apply_progression), "Use the chords typed in the box.").pack(side="left", padx=6)
        adv3 = ttk.Frame(r3)
        adv3.pack(side="left")
        self._adv_items.append((adv3, dict(side="left")))
        ct = ttk.Menubutton(adv3, text="Chord tools \u25be")
        cm = tk.Menu(ct, tearoff=0, bg=FIELD, fg=FG, activebackground=SEL, activeforeground="#ffffff", bd=0)
        cm.add_command(label="Import chords from a MIDI file", command=self.import_midi)
        cm.add_command(label="Chord Tree...", command=self.open_tree)
        cm.add_command(label="Learn from MIDI...", command=self.learn_midi)
        ct.config(menu=cm)
        ct.pack(side="left", padx=4)
        tip(ct, "Import chords from a MIDI file, build chords with the Chord Tree, or teach the app your own MIDI style.")

        goB = ttk.Button(btns, text="GO", style="Go.TButton", command=self.go, width=12)
        goB.pack(fill="x")
        tip(goB, "Make a brand-new idea: new chords and new notes.")
        bb = ttk.Frame(btns)
        bb.pack(fill="x", pady=(4, 0))
        gcB = ttk.Button(bb, text="New chords", command=self.gen_chords)
        gcB.pack(side="left", fill="x", expand=True)
        tip(gcB, "Change only the chords. The rest follows the new chords.")
        niB = ttk.Button(bb, text="New notes", command=self.gen_variation)
        niB.pack(side="left", fill="x", expand=True, padx=(4, 0))
        tip(niB, "Keep the same chords and bass. Make new notes on the melody-type tracks.")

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

        pwrap = tk.Frame(left, bg=PANEL)
        pwrap.pack(fill="x", padx=8, pady=(6, 0))
        self.simple_hint = tk.Label(pwrap, bg=PANEL, fg=MUTED, justify="left", anchor="w", wraplength=385,
                                    text="Simple mode: patterns, riffs and motifs are hidden (they keep their settings). Switch to Advanced to change them.")
        self._simple_items.append((self.simple_hint, dict(fill="x", pady=4)))
        pf = tk.Frame(pwrap, bg=PANEL)
        self.pat_frame = pf
        self._adv_items.append((pf, dict(fill="x")))
        tk.Label(pf, text="Patterns", bg=PANEL, fg="#ffffff", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 4))
        nbk = ttk.Notebook(pf)
        nbk.pack(fill="x")
        t1 = tk.Frame(nbk, bg=PANEL)
        t2 = tk.Frame(nbk, bg=PANEL)
        nbk.add(t1, text="Styles")
        nbk.add(t2, text="Melody")

        def prow(parent, r_, lab, var, vals, key_, tt):
            lb_ = tk.Label(parent, text=lab, bg=PANEL, fg=FG)
            lb_.grid(row=r_, column=0, sticky="w", pady=3, padx=(4, 0))
            cb = ttk.Combobox(parent, textvariable=var, values=vals, state="readonly", width=24)
            cb.grid(row=r_, column=1, columnspan=2, sticky="w", padx=(8, 0), pady=3)
            cb.bind("<<ComboboxSelected>>", lambda e, k=key_: self.pattern_picked(k))
            tip(lb_, tt)
            tip(cb, tt)

        prow(t1, 0, "Arp style", self.arp_style, engine.ARP_STYLES, "arp", "How the Arp track plays its notes (up, down, wave...).")
        prow(t1, 1, "Flow style", self.flow_style, engine.FLOW_STYLES, "flow", "How the Flow track moves slowly between notes.")
        prow(t1, 2, "Bass style", self.bass_style, engine.BASS_STYLES, "bass", "The rhythm of the bass track.")
        tk.Label(t1, text="Motion trk", bg=PANEL, fg=FG).grid(row=3, column=0, sticky="w", pady=(8, 3), padx=(4, 0))
        mf_ = tk.Frame(t1, bg=PANEL)
        mf_.grid(row=3, column=1, columnspan=2, sticky="w", padx=(8, 0), pady=(8, 3))
        c1 = ttk.Combobox(mf_, textvariable=self.motion_feel, values=engine.MOTION_FEELS, state="readonly", width=14)
        c1.pack(side="left")
        c2 = ttk.Combobox(mf_, textvariable=self.motion_no, values=engine.MOTION_NUMBERS, state="readonly", width=4)
        c2.pack(side="left", padx=(6, 0))
        tip(c1, "The feel of the Motion track (a gentle moving line).")
        tip(c2, "Which of the ready-made motion patterns to use.")
        for c_ in (c1, c2):
            c_.bind("<<ComboboxSelected>>", lambda e: self.pattern_picked("motion"))

        prow(t2, 0, "Tune style", self.mstyle, engine.MELODY_STYLES, "tune", "The kind of tune the Tune track plays.")
        prow(t2, 1, "Riff A-Z", self.riff, engine.RIFFS, "riff", "A ready-made short melody shape (riff) to build the tune from.")
        lb_ = tk.Label(t2, text="My motif", bg=PANEL, fg=FG)
        lb_.grid(row=2, column=0, sticky="w", pady=(8, 3), padx=(4, 0))
        me = ttk.Entry(t2, textvariable=self.motif_text, width=25)
        me.grid(row=2, column=1, columnspan=2, sticky="w", padx=(8, 0), pady=(8, 3))
        tip(me, "Your own short melody, e.g.  E5 F#5 A5 E5. It repeats in the bars you choose.")
        tk.Label(t2, text="In bars", bg=PANEL, fg=FG).grid(row=3, column=0, sticky="w", pady=3, padx=(4, 0))
        be = ttk.Entry(t2, textvariable=self.motif_bars, width=11)
        be.grid(row=3, column=1, sticky="w", padx=(8, 0), pady=3)
        tip(be, "Which bars play the motif, e.g.  3-4, 7-8. Empty = 3-4, 7-8.")
        bf_ = tk.Frame(t2, bg=PANEL)
        bf_.grid(row=3, column=2, sticky="w", padx=6)
        ttk.Button(bf_, text="Apply motif", command=lambda: self.motif_changed(True)).pack(side="left")
        ttk.Button(bf_, text="Tips", command=self.motif_tips).pack(side="left", padx=(4, 0))
        tk.Label(t2, text="Motif list", bg=PANEL, fg=FG).grid(row=4, column=0, sticky="w", pady=3, padx=(4, 0))
        self.motif_pick = tk.StringVar(value="")
        mp = ttk.Combobox(t2, textvariable=self.motif_pick, values=["Off"] + engine.MOTIF_NAMES, state="readonly", width=24)
        mp.grid(row=4, column=1, columnspan=2, sticky="w", padx=(8, 0), pady=3)
        mp.bind("<<ComboboxSelected>>", lambda e: self.pick_motif())
        tip(mp, "Ready-made motifs. Off = no motif. (Plays on both Melody and Tune tracks.)")
        for w_ in (me, be):
            w_.bind("<Return>", lambda e: self.motif_changed())
            w_.bind("<FocusOut>", lambda e: self.motif_changed())
        tk.Label(t2, text="Plays on a Tune or Melody track. Press Apply motif.",
                 bg=PANEL, fg=MUTED, justify="left", anchor="w", wraplength=360).grid(row=5, column=0, columnspan=3, sticky="w", pady=(4, 6), padx=4)

        right = tk.Frame(mid, bg=BG)
        right.pack(side="left", fill="both", expand=True)
        mf = tk.Frame(left, bg=PANEL)
        mf.pack(side="bottom", fill="x", pady=6)
        tk.Label(mf, text="Main", bg=PANEL, fg="#ffffff", font=("Segoe UI", 10, "bold")).pack(side="left", padx=(10, 12))
        ttk.Scale(mf, from_=0, to=127, variable=self.main_vol, length=200, command=self.on_main).pack(side="left")
        self.canvas = tk.Canvas(right, bg=BG, highlightthickness=0,
                                height=RULER + engine.NUM_TRACKS * LANE + CHORD_H)
        self.canvas.pack(side="top", fill="x")
        self.canvas.bind("<Configure>", lambda e: self.redraw())
        self.canvas.bind("<Button-1>", self.on_click)
        self.root.after(200, lambda: self.roll.bind("<Configure>", lambda e: self.redraw_roll()))

        tlf = tk.Frame(right, bg=BG)
        self.tlf = tlf
        self.tl_shown = False
        self.tlc = tk.Canvas(tlf, bg=BG, highlightthickness=0, height=TL_CH)
        self.tlc.pack(side="top", fill="x")
        self.tlc.bind("<Button-1>", self.tl_click)
        self.tlc.bind("<Configure>", lambda e: self.draw_tl())
        sbf = tk.Frame(tlf, bg=BG)
        sbf.pack(side="top", fill="x")
        tk.Button(sbf, text="+", width=3, command=lambda: self.tl_zoom_by(2.0), bg=FIELD, fg=FG, relief="flat",
                  bd=0, activebackground=SEL, highlightthickness=0).pack(side="right", padx=(2, 6))
        tk.Button(sbf, text="\u2212", width=3, command=lambda: self.tl_zoom_by(0.5), bg=FIELD, fg=FG, relief="flat",
                  bd=0, activebackground=SEL, highlightthickness=0).pack(side="right", padx=2)
        self.tl_sb = ttk.Scrollbar(sbf, orient="horizontal", command=self.tl_scroll)
        self.tl_sb.pack(side="left", fill="x", expand=True, padx=(KEY_W, 4), pady=2)
        self.roll = tk.Canvas(right, bg=BG, highlightthickness=0, height=200)
        self.roll.pack(side="top", fill="both", expand=True)
        self.roll.config(height=120)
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
        self.vcanvas.bind("<Configure>", lambda e: self.redraw_vel())
        self.vcanvas.bind("<B1-Motion>", self.vel_drag)
        self.vcanvas.bind("<ButtonRelease-1>", self.vel_release)

        self.apply_mode()
        if not self.midi.ok:
            self.status.config(text="Preview: Windows only")

    def apply_mode(self):
        adv = bool(self.adv.get())
        save_ui_mode("advanced" if adv else "simple")
        for w, opt in self._adv_items:
            w.pack_forget()
        for w, opt in self._simple_items:
            w.pack_forget()
        for w, opt in (self._adv_items if adv else self._simple_items):
            o = dict(opt)
            ref = o.get("after")
            if ref is not None and not ref.winfo_ismapped():
                o.pop("after")
            w.pack(**o)
        self.status.config(text="Advanced mode: all controls shown." if adv else "Simple mode: the basics only. Hidden controls keep their settings.")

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
        sc = ttk.Scale(line2, from_=0, to=127, variable=v["vol"], length=86,
                       command=lambda val, i=i: self.on_mix(i))
        sc.pack(side="left")
        tk.Label(line2, text="Pan", bg=PANEL, fg=MUTED).pack(side="left", padx=(10, 4))
        pn = ttk.Scale(line2, from_=0, to=127, variable=v["pan"], length=60,
                       command=lambda val, i=i: self.on_pan(i))
        pn.pack(side="left")
        pn.bind("<Double-Button-1>", lambda e, i=i: (v["pan"].set(64), self.on_pan(i)))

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
            auto_chords=bool(self.auto_on.get()), auto_flavour=self.auto_flavour.get(), auto_mixed=bool(self.auto_mixed.get()), auto_full=bool(self.auto_full.get()), sevenths=self.ext.get() != "Triads", rich=self.ext.get().startswith("Rich"), style_strength=float(self.style.get()), melody_style=self.mstyle.get(), arp_style=self.arp_style.get(), flow_style=self.flow_style.get(), riff=self.riff.get(), motion_feel=self.motion_feel.get(), bass_style=self.bass_style.get(), motion_no=int(self.motion_no.get() or 1), motif_text=self.motif_text.get(), motif_bars=self.motif_bars.get(), progs=(None if self.variety.get() in ("Medium", "High") else self.cur_progs), flow=self.flow_profile, vel_shift=self.vel_shift, clean=(self.notes_mode.get() == "Clean"),
            pedal=bool(self.pedal_on.get()), expr=bool(self.expr_on.get()))

    def sync_track(self, i):
        cfg, v = self.tracks[i], self.tv[i]
        cfg.mode = v["mode"].get()
        cfg.program = engine.INSTRUMENTS.get(v["inst"].get(), 0)
        try:
            cfg.octave = max(0, min(8, int(v["oct"].get()) + 1))   # shown like Ableton: C3 = 60
        except (tk.TclError, ValueError):
            pass
        cfg.vol = int(float(v["vol"].get()))
        cfg.pan = int(float(v["pan"].get()))
        cfg.mute = bool(v["mute"].get())
        cfg.solo = bool(v["solo"].get())

    def on_notes_mode(self):
        # same seeds, so you can compare Normal and Clean directly
        self.full = None
        self.full_parts = []
        self.full_info.config(text="")
        for i in range(engine.NUM_TRACKS):
            self.sync_track(i)
        st = self.settings()
        for k, sec in enumerate(self.sections):
            if sec is not None:
                self.sections[k] = engine.regenerate(sec, st, self.tracks)
        self.redraw()
        self.restart_if_playing()
        self.status.config(text="Notes: %s (press Build full track again for the long version)" % self.notes_mode.get())

    def apply_variety(self):
        lvl = self.variety.get()
        if lvl == "Off":
            return
        d = {"Low": 3, "Medium": 6, "High": 8}[lvl]
        self.bpm.set(max(40, min(160, self.preset_bpm + random.randint(-d, d))))
        if lvl == "Medium":
            self.key.set(random.choice(["C", "D", "E", "F", "G", "A", "A#"]))
        elif lvl == "High":
            self.key.set(random.choice(engine.NOTE_NAMES))

    def apply_layers(self, redo=True):
        mode = self.layers.get()
        for i in range(engine.NUM_TRACKS):
            v = self.tv[i]
            m = v["mode"].get()
            if mode == "Minimal":
                v["mute"].set(m in ("Chord", "Arp", "Rhythm", "Strings", "Drums"))
            elif mode == "Full":
                v["mute"].set(m == "Drums")
            else:
                v["mute"].set(self.preset_mutes[i])
            self.sync_track(i)
        if redo:
            self.full = None
            self.full_parts = []
            self.full_info.config(text="")
            self.redraw()
            self.status.config(text="Layers: %s (press Build full track again for the long version)" % self.layers.get())
            self.restart_if_playing()

    def show_tl(self, on=True):
        if on and not self.tl_shown:
            self.tlf.pack(side="top", fill="x", before=self.roll)
            self.tl_shown = True
            self.draw_tl()
        elif not on and self.tl_shown:
            self.tlf.pack_forget()
            self.tl_shown = False

    def toggle_tl(self):
        self.show_tl(not self.tl_shown)

    def pick_preset(self, name):
        self.preset.set(name)
        self.apply_preset(name)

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
        self.flow_profile = pr.get("flow")
        self.vel_shift = pr.get("vel", 0)
        self.preset_bpm = pr["bpm"]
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
            v["pan"].set(64)
            v["mute"].set(muted)
            self.preset_mutes[i] = muted
            v["solo"].set(False)
            self.sync_track(i)
            self.tracks[i].regen = 0
        self.apply_layers(redo=False)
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

    @undoable
    def go(self):
        was = self.is_playing() and not self.play_full
        try:
            seed = int(self.seed.get())
        except ValueError:
            seed = None
        if seed is None or not self.lock.get():
            seed = random.randrange(1, 999999)
        self.seed.set(str(seed))
        if not self.lock.get():
            self.apply_variety()
        for i in range(engine.NUM_TRACKS):
            self.sync_track(i)
        self.sections[self.cur] = engine.generate_section(self.settings(), self.tracks, seed)
        self.redraw()
        if was:
            self.play()

    @undoable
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

    @undoable
    def regen_one(self, i):
        sec = self.current()
        if sec is None:
            return
        self.sync_track(i)
        engine.regen_track(sec, self.settings(), self.tracks, i)
        self.redraw()
        self.restart_if_playing()

    @undoable
    def gen_chords(self):
        sec = self.current()
        if sec is None:
            return self.go()
        st = self.settings()
        chords = engine.gen_chords(st, random.Random(random.randrange(1 << 30)), sec.bars)
        engine.set_chords(sec, st, self.tracks, chords)
        self.redraw()
        self.restart_if_playing()

    @undoable
    def gen_variation(self):
        sec = self.current()
        if sec is None:
            return self.go()
        engine.vary(sec, self.settings(), self.tracks)
        self.redraw()
        self.restart_if_playing()

    def on_mode(self, i):
        if self.tv[i]["mode"].get() == "Motion":
            if self.motion_feel.get() == "Off":
                self.motion_feel.set("Adagio")
            self.tv[i]["oct"].set(3)
            self.tv[i]["mute"].set(False)
            self.status.config(text="Motion track: pick the feel and number in Patterns > Styles > Motion trk.")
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

    def on_pan(self, i):
        self.sync_track(i)
        self.midi.send(0xB0 | engine.channel_of(i, self.tracks[i]), 10, self.tracks[i].pan)

    def on_main(self, _v=None):
        val = int(float(self.main_vol.get()))
        for i, cfg in enumerate(self.tracks):
            self.midi.send(0xB0 | engine.channel_of(i, cfg), 7, val)

    def push_undo(self):
        if any(x is not None for x in self.sections):
            if self.undo and self.undo[-1][0] == self.sections and self.undo[-1][1] == self.cur:
                return
            self.undo.append((copy.deepcopy(self.sections), self.cur))
            del self.undo[:-40]
            self.redo = []

    def _restore(self, snap):
        self.sections, self.cur = copy.deepcopy(snap[0]), snap[1]
        self.sec_var.set(self.cur)
        self.redraw()
        self.restart_if_playing()

    def do_undo(self):
        if not self.undo:
            self.status.config(text="Nothing to undo")
            return
        self.redo.append((copy.deepcopy(self.sections), self.cur))
        self._restore(self.undo.pop())
        self.status.config(text="Undo")

    def do_redo(self):
        if not self.redo:
            self.status.config(text="Nothing to redo")
            return
        self.undo.append((copy.deepcopy(self.sections), self.cur))
        self._restore(self.redo.pop())
        self.status.config(text="Redo")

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
        # keep playing from the start of the bar we are in, so changes feel seamless
        if self.is_playing() and not self.play_full:
            start = 0.0
            try:
                old_spb = getattr(self, "play_spb", 0.0)
                bpb = getattr(self, "play_bpb", 4)
                total = self.play_ranges[-1][1] if self.play_ranges else 0.0
                if old_spb > 0 and total > 0:
                    pos = (time.perf_counter() - self.t0) % total
                    bar = int(pos / (old_spb * bpb))
                    start = bar * bpb * 60.0 / max(1, self.bpm.get())
            except Exception:
                start = 0.0
            self.play(start=start)

    def audible(self, i):
        return engine.audible(self.tracks)[i]

    def play(self, full=False, start=0.0):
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
        msgs = engine.to_messages(secs, st, self.tracks, self.main_vol.get())
        spb = 60.0 / st.bpm
        ranges, acc = [], 0.0
        for k, s in zip(idx, secs):
            ranges.append((acc, acc + s.total_beats * spb, k))
            acc += s.total_beats * spb
        length = acc
        self.play_idx, self.play_ranges = idx, ranges
        self.play_spb, self.play_bpb = spb, st.bpb
        self.stop_evt = stop = threading.Event()

        for i, cfg in enumerate(self.tracks):
            if cfg.mode != "Drums":
                self.midi.send(0xC0 | engine.channel_of(i, cfg), cfg.program, 0)

        def run():
            first = True
            while not stop.is_set():
                s0 = start if first else 0.0
                first = False
                if s0 >= length:
                    s0 = 0.0
                self.t0 = time.perf_counter() - s0
                for t, _, status, d1, d2, tr in msgs:
                    if t < s0 and status & 0xF0 not in (0xB0, 0xC0):
                        continue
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
        pos = 0.0
        self.tlc.itemconfigure("tph", state="hidden")
        self.vcanvas.itemconfigure("vph", state="hidden")
        self.roll.itemconfigure("rph", state="hidden")
        if self.is_playing() and self.play_ranges:
            total = self.play_ranges[-1][1]
            pos = (time.perf_counter() - self.t0) % total
            if self.play_full:
                if self.full_parts:
                    ftot, span, v0 = self.tl_view()
                    if self.tl_z > 1.0 and not (v0 <= pos <= v0 + span):
                        self.tl_off = (pos - 0.1 * span) / ftot
                        self.draw_tl()
                        ftot, span, v0 = self.tl_view()
                    x = KEY_W + (pos - v0) / span * max(1, self.tlc.winfo_width() - KEY_W)
                    self.tlc.coords("tph", x, 0, x, TL_CH)
                    self.tlc.itemconfigure("tph", state="normal")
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
        st_ = self.settings()
        beats = pos * st_.bpm / 60.0
        bpb_ = max(1, st_.bpb)
        self.pos_label.config(text="%03d.%d   %s" % (int(beats // bpb_) + 1, int(beats % bpb_) + 1, self.clock(pos)))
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

    def plan_tips(self):
        messagebox.showinfo(
            "Custom plan",
            "Type the parts in order, each with its number of bars:\n\n"
            "    Intro 8, A 16, B 16, A 16, Outro 4\n\n"
            "Parts you can use: Intro, A, B, C, Dev, Peak, Break, Reprise, Release, Outro.\n"
            "A second A comes back lighter (a reprise). Each part is 4 to 64 bars.\n"
            "When this box has text, Build full track uses it instead of Length.\n"
            "Leave it empty to use the normal Story plan.\n\n"
            "Chords: A uses your chords (the section you are on).\n"
            "- Auto chords OFF: B and C use your own section B and C chords if you made them "
            "(buttons A-F), otherwise new ones.\n"
            "- Auto chords ON: the app writes the chords of every part in the flavour you pick "
            "(Family, Circle of fifths, 7th, 9th). Mixed flavours gives each part its own.\n"
            "- 'Apply to Build full track' also uses Auto chords when the plan box is empty.")

    def auto_changed(self):
        if self.auto_on.get():
            mixed = self.auto_mixed.get()
            self.status.config(text="Auto chords ON: %s. Press Build full track."
                               % ("a different flavour for each part" if mixed else self.auto_flavour.get()))
        else:
            self.status.config(text="Auto chords OFF: Build full track uses your own chords (as before).")

    def build_full(self):
        sec = self.current()
        if sec is None:
            self.go()
            sec = self.current()
        for i in range(engine.NUM_TRACKS):
            self.sync_track(i)
        st = self.settings()
        plan, warns = engine.parse_custom_plan(self.plan_text.get())
        if self.plan_text.get().strip() and not plan:
            messagebox.showwarning("Custom plan", "Could not read the plan.\n\n" + "\n".join(warns) +
                                   "\n\nWrite it like:  Intro 8, A 16, B 16, A 16, Outro 4")
            return
        user_secs = [list(x.chords) if x is not None else None for x in self.sections]
        self.full, self.full_parts = engine.build_arrangement(
            st, self.tracks, self.minutes() * 60, sec.chords, sec.seed,
            story=(self.structure.get() == "Story" or (st.auto_chords and st.auto_full)),
            plan=plan or None, user_secs=user_secs)
        self.full_bpm = st.bpm
        total = self.full_parts[-1][4]
        note = "your chords are the Theme"
        if plan:
            note = "Custom plan: " + ", ".join("%s %d" % (p[0].replace("Main ", ""), p[2]) for p in self.full_parts)
            if len(note) > 70:
                note = "Custom plan, %d parts" % len(self.full_parts)
        if st.auto_chords:
            if plan or st.auto_full:
                note += " | Auto chords: " + ("mixed" if st.auto_mixed else st.auto_flavour)
            else:
                note += " | Auto chords waiting (type a plan or tick Apply to Build full track)"
        self.full_info.config(text="Full track %s  -  %d sections (%s)" %
                              (self.clock(total), len(self.full), note))
        if warns:
            self.status.config(text="Custom plan: " + "; ".join(warns))
        self.show_tl(True)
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
            f.write(engine.to_midi(self.full, self.settings(), self.tracks, self.main_vol.get()))
        self.status.config(text="Saved: " + path)

    def export_stems(self):
        if self.full:
            secs, tag = list(self.full), "full"
        else:
            secs = [s for s in self.sections if s is not None]
            tag = "song"
        if not secs:
            self.status.config(text="Nothing to export yet - press GO first")
            return
        for i in range(engine.NUM_TRACKS):
            self.sync_track(i)
        folder = filedialog.askdirectory(title="Choose a folder for the track files")
        if not folder:
            return
        st = self.settings()
        ok = engine.audible(self.tracks)
        base = "%s_%s_%s" % (self.active.replace(" + ", "_").replace(" & ", "_").replace(" ", "_"),
                             self.key.get().replace("#", "s"), tag)
        written = 0
        for i, cfg in enumerate(self.tracks):
            if not ok[i] or not any(sec.notes[i] for sec in secs):
                continue
            path = os.path.join(folder, "%s_track%d_%s.mid" % (base, i + 1, cfg.mode))
            with open(path, "wb") as f:
                f.write(engine.to_midi(secs, st, self.tracks, self.main_vol.get(), only=i))
            written += 1
        self.status.config(text="Saved %d track files in %s" % (written, folder))

    # ---- project save / open -----------------------------------------------------------
    def save_project(self):
        for i in range(engine.NUM_TRACKS):
            self.sync_track(i)
        data = {
            "app": "CalmComposer", "version": 1,
            "ui": {"key": self.key.get(), "scale": self.scale.get(), "bpm": int(self.bpm.get()),
                   "bars": int(self.bars.get()), "bpb": int(self.bpb.get()), "npb": int(self.npb.get()),
                   "ext": self.ext.get(), "cx": float(self.cx.get()), "pop": float(self.pop.get()),
                   "swing": float(self.swing.get()), "human": float(self.human.get()), "style": float(self.style.get()), "mstyle": self.mstyle.get(), "arp_style": self.arp_style.get(), "flow_style": self.flow_style.get(), "riff": self.riff.get(), "motion_feel": self.motion_feel.get(), "bass_style": self.bass_style.get(), "motion_no": self.motion_no.get(), "motif_text": self.motif_text.get(), "motif_bars": self.motif_bars.get(),
                   "seed": self.seed.get(), "lock": bool(self.lock.get()), "length": self.length.get(),
                   "structure": self.structure.get(), "layers": self.layers.get(),
                   "plan_text": self.plan_text.get(), "auto_on": bool(self.auto_on.get()),
                   "auto_flavour": self.auto_flavour.get(), "auto_mixed": bool(self.auto_mixed.get()),
                   "auto_full": bool(self.auto_full.get()),
                   "notes_mode": self.notes_mode.get(), "variety": self.variety.get(),
                   "main_vol": int(self.main_vol.get()), "pedal": bool(self.pedal_on.get()),
                   "expr": bool(self.expr_on.get()), "song_mode": bool(self.song_mode.get())},
            "preset": {"name": self.active, "progs": self.cur_progs, "flow": self.flow_profile,
                       "vel": self.vel_shift, "bpm": self.preset_bpm, "mutes": self.preset_mutes},
            "tracks": [{"mode": v["mode"].get(), "inst": v["inst"].get(), "oct": int(v["oct"].get()),
                        "vol": int(float(v["vol"].get())), "pan": int(float(v["pan"].get())),
                        "mute": bool(v["mute"].get()), "solo": bool(v["solo"].get()),
                        "regen": self.tracks[i].regen} for i, v in enumerate(self.tv)],
            "cur": self.cur,
            "sections": [dataclasses.asdict(x) if x is not None else None for x in self.sections],
            "full": [dataclasses.asdict(x) for x in self.full] if self.full else None,
            "full_parts": self.full_parts or [],
        }
        name = "%s_%s.calmproject" % (self.active.replace(" + ", "_").replace(" & ", "_").replace(" ", "_"),
                                      self.key.get().replace("#", "s"))
        path = filedialog.asksaveasfilename(defaultextension=".calmproject", initialfile=name,
                                            filetypes=[("CalmComposer project", "*.calmproject")])
        if not path:
            return
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        self.status.config(text="Project saved: " + path)

    @staticmethod
    def _sec_from(d):
        if d is None:
            return None
        d = dict(d)
        d["chords"] = [engine.Chord(**c) for c in d["chords"]]
        d["notes"] = [[engine.Note(**n) for n in tr] for tr in d["notes"]]
        return engine.Section(**d)

    def open_project(self):
        path = filedialog.askopenfilename(filetypes=[("CalmComposer project", "*.calmproject")])
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            ui, pr = data["ui"], data["preset"]
            sections = [self._sec_from(x) for x in data["sections"]]
            full = [self._sec_from(x) for x in data["full"]] if data.get("full") else None
        except Exception as e:
            messagebox.showerror("Open project", "This file could not be opened:\n%s" % e)
            return
        self.stop()
        pairs = [(self.key, "key"), (self.scale, "scale"), (self.bpm, "bpm"), (self.bars, "bars"),
                 (self.bpb, "bpb"), (self.npb, "npb"), (self.ext, "ext"), (self.cx, "cx"), (self.pop, "pop"),
                 (self.swing, "swing"), (self.human, "human"), (self.style, "style"), (self.mstyle, "mstyle"), (self.arp_style, "arp_style"), (self.flow_style, "flow_style"), (self.riff, "riff"), (self.motion_feel, "motion_feel"), (self.bass_style, "bass_style"), (self.motion_no, "motion_no"), (self.motif_text, "motif_text"), (self.motif_bars, "motif_bars"), (self.seed, "seed"), (self.lock, "lock"),
                 (self.length, "length"), (self.structure, "structure"), (self.layers, "layers"),
                 (self.plan_text, "plan_text"), (self.auto_on, "auto_on"), (self.auto_flavour, "auto_flavour"),
                 (self.auto_mixed, "auto_mixed"), (self.auto_full, "auto_full"),
                 (self.notes_mode, "notes_mode"), (self.variety, "variety"), (self.main_vol, "main_vol"),
                 (self.pedal_on, "pedal"), (self.expr_on, "expr"), (self.song_mode, "song_mode")]
        for var, k in pairs:
            if k in ui:
                try:
                    var.set(ui[k])
                except (tk.TclError, ValueError):
                    pass
        for var_ in (self.arp_style, self.flow_style, self.mstyle, self.bass_style):   # older projects
            if var_.get() in ("Random", "Learned", "Motif", ""):
                var_.set("Off (generator)")
        self.active = pr.get("name", self.active)
        self.preset.set(self.active)
        self.cur_progs = pr.get("progs")
        self.flow_profile = pr.get("flow")
        self.vel_shift = pr.get("vel", 0)
        self.preset_bpm = pr.get("bpm", self.preset_bpm)
        self.preset_mutes = list(pr.get("mutes", self.preset_mutes))
        for i, t in enumerate(data["tracks"][:engine.NUM_TRACKS]):
            v = self.tv[i]
            for k in ("mode", "inst", "oct", "vol", "pan", "mute", "solo"):
                try:
                    v[k].set(t[k])
                except (tk.TclError, ValueError, KeyError):
                    pass
            self.sync_track(i)
            self.tracks[i].regen = t.get("regen", 0)
        self.sections = (sections + [None] * 6)[:6]
        self.cur = min(5, max(0, int(data.get("cur", 0))))
        self.sec_var.set(self.cur)
        self.full = full
        self.full_parts = data.get("full_parts") or []
        self.undo, self.redo = [], []
        self.on_main(None) if False else None
        self.redraw()
        if self.full:
            self.show_tl(True)
        self.status.config(text="Project opened: " + path)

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
            f.write(engine.to_midi(secs, self.settings(), self.tracks, self.main_vol.get()))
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
                               fill="#090909" if black else "#dfe2ec", outline="")
            if p % 12 == 0:
                c.create_text(KEY_W - 5, y + rh / 2, text="C%d" % (p // 12 - 2), anchor="e",
                              fill="#3a3a3a", font=("Segoe UI", 7, "bold"))
                c.create_line(KEY_W, y + rh, c.winfo_width(), y + rh, fill="#2b2b2b")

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
                    c.create_text(KEY_W - 5, ly + (LANE - 6) / 6.0, text=nm, anchor="e", fill="#3a3a3a",
                                  font=("Segoe UI", 7, "bold"))
            else:
                lo, hi = self.lane_range(i, sec)
                self.draw_keys(c, i, y0, lo, hi, (LANE - 4) / float(hi - lo + 1), COLORS[i])
        for beat in range(total + 1):
            x = self.xb(beat, total, w)
            bar = beat % sec.bpb == 0
            c.create_line(x, RULER if not bar else 0, x, height, fill=GRID if bar else "#1c1c1c")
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
        c.create_line(0, 0, 0, height, fill="#ffffff", tags="ph", state="hidden")
        if self.root.focus_get() is not self.prog_entry:
            self.prog_text.set("  ".join(engine.chord_label(st, ch) for ch in sec.chords))
        self.redraw_vel()
        self.redraw_roll()
        self.draw_tl()
        self.refresh_chips()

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
                c.create_text(6, y + rh / 2, text=nm[:2], anchor="w", fill="#3a3a3a", font=("Segoe UI", 9, "bold"))
                c.create_line(KEY_W + 24, y + rh, w, y + rh, fill="#2b2b2b")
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
                c.create_rectangle(kw, y, w, y + rh, fill="#101010" if black else BG2, outline="")
                c.create_line(kw, y, w, y, fill="#2b2b2b" if p % 12 == 0 else "#1a1a1a")
                c.create_rectangle(0, y, kw - 2 if not black else kw * 0.62, y + max(rh - 0.6, 1),
                                   fill="#090909" if black else "#dfe2ec", outline="")
                if not black and (p % 12 == 0 or rh >= 13):
                    c.create_text(kw - 5, y + rh / 2, anchor="e", fill="#3a3a3a",
                                  text="%s%d" % (engine.CHORD_NAMES[p % 12], p // 12 - 2),
                                  font=("Segoe UI", 8, "bold" if p % 12 == 0 else "normal"))
            for beat in range(total + 1):
                x = kw + beat / total * (w - kw)
                c.create_line(x, 0, x, h, fill=GRID if beat % sec.bpb == 0 else "#1c1c1c")
            for n in sec.notes[i]:
                x0 = kw + n.start / total * (w - kw)
                x1 = kw + (n.start + n.dur) / total * (w - kw)
                y = 2 + (hi - n.pitch) * rh
                c.create_rectangle(x0, y + 1, max(x1 - 1, x0 + 3), y + max(rh - 1, 3), fill=color, outline="")
        c.create_text(w - 8, 10, anchor="e", fill=MUTED, font=("Segoe UI", 8),
                      text="Track %d (%s) - click to add / remove a note" % (i + 1, cfg.mode))
        c.create_line(0, 0, 0, h, fill="#ffffff", tags="rph", state="hidden")

    @undoable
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
            c.create_line(KEY_W, y, w, y, fill="#3a3a3a")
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
            self.push_undo()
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

    @undoable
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

    @undoable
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

    # ---- timeline of clips (full track) -----------------------------------------------------
    def tl_view(self):
        total = self.full_parts[-1][4]
        z = max(1.0, self.tl_z)
        self.tl_off = max(0.0, min(1.0 - 1.0 / z, self.tl_off))
        return total, total / z, self.tl_off * total

    def draw_tl(self):
        c = self.tlc
        c.delete("all")
        w = c.winfo_width()
        if w < 60:
            return
        pw = max(1, w - KEY_W)
        c.create_text(KEY_W / 2, 44, text="Full\ntrack", fill=MUTED, font=("Segoe UI", 8), justify="center")
        if not self.full_parts:
            c.create_rectangle(KEY_W + 2, 24, w - 4, 64, outline=GRID, fill=BG2)
            c.create_text(KEY_W + pw / 2, 44, fill=MUTED, text="Pick a Length (and a Release target in the Preset menu), then press  Build full track")
            self.tl_sb.set(0, 1)
            return
        total, span, v0 = self.tl_view()
        st = self.settings()
        bar_sec = st.bpb * 60.0 / st.bpm

        def X(t):
            return KEY_W + (t - v0) / span * pw

        step = next((b for b in (1, 2, 4, 8, 16, 32, 64, 128, 256, 512) if b * bar_sec / span * pw >= 46), 512)
        k = int(v0 / bar_sec / step) * step
        while k * bar_sec < v0 + span + bar_sec:
            x = X(k * bar_sec)
            if x >= KEY_W - 1:
                c.create_line(x, 12, x, 22, fill=GRID)
                c.create_text(x + 3, 2, text=str(k + 1), anchor="nw", fill=MUTED, font=("Segoe UI", 7))
            k += step
        for label, kind, bars, a0, a1 in self.full_parts:
            x0, x1 = max(KEY_W, X(a0)), min(w, X(a1))
            if x1 <= KEY_W or x0 >= w:
                continue
            c.create_rectangle(x0 + 1, 24, x1 - 1, 64, fill=TL_COLORS.get(kind, DIM), outline="#8cc2ff")
            if x1 - x0 > 70:
                c.create_text(x0 + 8, 29, text=label, anchor="nw", fill="#ffffff", font=("Segoe UI", 8, "bold"))
                c.create_text(x0 + 8, 45, text="%d bars" % bars, anchor="nw", fill="#cfe4ff", font=("Segoe UI", 8))
        tstep = next((t for t in (1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 1200) if t / span * pw >= 80), 1200)
        t = int(v0 / tstep) * tstep
        while t < v0 + span + tstep:
            x = X(t)
            if x >= KEY_W - 1:
                c.create_line(x, 66, x, 72, fill=GRID)
                c.create_text(x + 3, 72, text=self.clock(t), anchor="nw", fill=MUTED, font=("Consolas", 8))
            t += tstep
        self.tl_sb.set(self.tl_off, self.tl_off + 1.0 / max(1.0, self.tl_z))
        c.create_line(0, 0, 0, TL_CH, fill="#ffffff", width=2, tags="tph", state="hidden")

    def tl_scroll(self, *a):
        if not self.full_parts:
            return
        if a[0] == "moveto":
            self.tl_off = float(a[1])
        elif a[0] == "scroll":
            self.tl_off += int(a[1]) * 0.1 / max(1.0, self.tl_z)
        self.draw_tl()

    def tl_zoom_by(self, f):
        if not self.full_parts:
            return
        total, span, v0 = self.tl_view()
        centre = (v0 + span / 2.0) / total
        self.tl_z = max(1.0, min(64.0, self.tl_z * f))
        self.tl_off = centre - 0.5 / self.tl_z
        self.draw_tl()

    def tl_click(self, e):
        if not self.full_parts or e.x < KEY_W:
            return
        total, span, v0 = self.tl_view()
        pw = max(1, self.tlc.winfo_width() - KEY_W)
        t = max(0.0, min(total - 0.05, v0 + (e.x - KEY_W) / float(pw) * span))
        if self.ensure_full():
            self.play(full=True, start=t)

    def rewind(self):
        self.stop()
        self.tl_off = 0.0
        self.draw_tl()

    def refresh_chips(self):
        st = self.settings()
        self.chip_bpm.config(text="%d BPM" % st.bpm)
        self.chip_sig.config(text="%d/4" % st.bpb)
        sc = {"Major": "maj", "Minor": "min"}.get(st.scale, st.scale.lower()[:4])
        self.chip_key.config(text="%s %s" % (engine.CHORD_NAMES[st.key], sc))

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
        self.push_undo()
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
        cur = self.current().chords[bar] if self.current() and bar < len(self.current().chords) else None
        if cur is not None:
            bm = tk.Menu(menu, tearoff=0)
            bm.add_command(label="Root (no slash)", command=lambda: self.set_chord(bar, engine.Chord(cur.root, cur.q)))
            for absolute in range(12):
                rel = (absolute - st.key) % 12
                if rel != cur.root:
                    bm.add_command(label="/" + engine.CHORD_NAMES[absolute],
                                   command=lambda rel=rel: self.set_chord(bar, engine.Chord(cur.root, cur.q, rel)))
            menu.add_cascade(label="Bass note (slash chord)", menu=bm)
        try:
            menu.tk_popup(e.x_root, e.y_root)
        finally:
            menu.grab_release()

    def type_chord(self, bar):
        text = simpledialog.askstring("Chord", "Type a chord, for example  Am   F#m7   Bbmaj7   E/G#  (slash = bass note):",
                                      parent=self.root)
        if not text:
            return
        c = engine.parse_chord(self.settings(), text)
        if c is None:
            self.status.config(text="Not a chord: " + text)
            return
        self.set_chord(bar, c)

    @undoable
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

    @undoable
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
        tfr = tk.Frame(win, bg=PANEL)
        tfr.pack(fill="both", expand=True, padx=8, pady=6)
        tree = ttk.Treeview(tfr, show="tree", selectmode="browse")
        tsb = ttk.Scrollbar(tfr, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=tsb.set)
        tsb.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True)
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
        chords = [engine.Chord((root - key) % 12, q, -1 if b is None else (b - key) % 12)
                  for (root, q), b in zip(r["chords"], r["basses"])]
        self._use_chords(chords, bars, "Library: %d chords from %s" % (n, os.path.basename(path)))

    @undoable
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

    def learn_midi(self):
        if self.current() is None:
            return
        path = filedialog.askopenfilename(title="Choose a piano MIDI file to learn the style from",
                                          filetypes=[("MIDI files", "*.mid *.midi"), ("All files", "*.*")])
        if not path:
            return
        try:
            with open(path, "rb") as f:
                prof, key, mode = engine.learn_profile(f.read())
        except Exception as ex:
            messagebox.showerror("Learn from MIDI", "Could not learn from this file.\n\n%s" % ex)
            return
        self.flow_profile = prof
        self.cur_progs = None
        self.key.set(engine.NOTE_NAMES[key])
        self.scale.set(mode)
        v = self.tv[0]
        v["mode"].set("Flow")
        v["inst"].set("Acoustic Piano")
        v["mute"].set(False)
        for i in range(1, engine.NUM_TRACKS):
            self.tv[i]["mute"].set(True)
        for i in range(engine.NUM_TRACKS):
            self.sync_track(i)
        self.go()
        self.status.config(text="Learned from %s: %d bar patterns, %.1f notes/sec. Style slider = how closely it follows them. GO for new variations." % (
            os.path.basename(path), len(prof.get("tpl", [])), prof["rate"]))

    def pattern_picked(self, which):
        """Style buttons: each one plays on its own track type. Riff and Tune style share the Tune track."""
        msg = ""
        if which == "tune" and self.riff.get() != "Off":
            self.riff.set("Off")
            msg = "Riff set to Off so this Tune style can play. "
        need = {"arp": "Arp", "flow": "Flow", "tune": "Tune", "riff": "Tune", "bass": "Bass", "motion": "Motion"}[which]
        if which == "motion" and self.motion_feel.get() == "Off":
            msg += "Motion is Off, so Motion tracks are silent. "
        if not any(t.mode == need and not t.mute for t in self.tracks):
            msg += "No %s track is playing: set one track's type to %s and unmute it." % (need, need)
        self.regen_same()
        if msg:
            self.status.config(text=msg.strip())

    def pick_motif(self):
        name = self.motif_pick.get()
        if not name:
            return
        if name == "Off":
            self.motif_text.set("")
            self.motif_bars.set("")
            self.motif_changed(True)
            return
        self.motif_text.set(engine.motif_preset_text(self.settings(), name))
        self.motif_changed(True)

    def motif_changed(self, force=False):
        if not force and getattr(self, "_motif_last", None) == (self.motif_text.get(), self.motif_bars.get()):
            return
        self._motif_last = (self.motif_text.get(), self.motif_bars.get())
        warn = engine.motif_warnings(self.settings(), self.motif_text.get()) if self.motif_text.get().strip() else []
        if warn:
            self.status.config(text="Motif: " + "  |  ".join(warn))
        if self.current() is not None:
            self.regen_same()
            has = any(t.mode in ("Tune", "Melody") and not t.mute for t in self.tracks)
            if warn:
                msg = "Motif: " + "  |  ".join(warn)
            elif not self.motif_text.get().strip():
                msg = "Motif cleared."
            elif not has:
                msg = "Motif needs a Tune or Melody track that is not muted. Change one track's type to Tune."
            else:
                msg = "Motif applied."
            self.status.config(text=msg)

    def motif_tips(self):
        messagebox.showinfo("My motif - tips", (
            "HOW TO WRITE IT\n"
            "Type note names with the octave, separated by spaces:   E5 F#5 A5 E5\n"
            "Dashes work too:  E5 - F#5 - A5 - E5.\n"
            "Each note lasts 1 beat. Add :2 for 2 beats (A5:2). Use r for a rest (E5 r G5). "
            "The last note rings until the end of the bar.\n\n"
            "WHERE IT PLAYS\n"
            "'in bars' is the bar numbers of the section, for example 3-4, 7-8. "
            "The motif starts in every bar you list. Leave it empty = bars 3-4 and 7-8 "
            "(the second half of each 4 bars).\n\n"
            "TIPS FOR RELAXING MUSIC\n"
            "- Use only notes of your key. In A major: A B C# D E F# G#. "
            "The app warns you if a note is outside the key.\n"
            "- Keep it 3-5 notes, in one octave (C5-C6 is a nice singing range).\n"
            "- Start or end on a note of the chord playing in that bar.\n"
            "- Let the last note be long. Leave empty bars so it can breathe.\n"
            "- Use it only a few times, like a bird far away. Repeating it every bar gets boring.\n"
            "- If you change the Key, retype the notes: the motif uses exact notes.\n"
            "- It plays on a Tune or Melody track (not muted). Make it softer with that track's Volume slider.\n"
            "- Press Apply (or Enter) after typing. The Motif list fills the box with ready-made motifs in your key."))

    def quality_check(self):
        sec = self.current()
        if sec is None:
            return
        for i in range(engine.NUM_TRACKS):
            self.sync_track(i)
        lines = engine.quality_report(self.settings(), self.tracks, sec)
        messagebox.showinfo("Quality check", "\n\n".join(lines))

    FAV_PATH = os.path.join(os.path.expanduser("~"), "calmcomposer_favourites.json")

    def _favs(self):
        try:
            with open(self.FAV_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []

    def fav_add(self):
        if self.current() is None:
            return
        favs = self._favs()
        favs.append({"seed": self.seed.get(), "preset": self.active, "key": self.key.get(),
                     "scale": self.scale.get(), "bpm": int(self.bpm.get()), "ext": self.ext.get()})
        try:
            with open(self.FAV_PATH, "w", encoding="utf-8") as f:
                json.dump(favs, f)
            self.status.config(text="Saved to Favourites (%d total). Project > Favourites... to reload." % len(favs))
        except Exception as ex:
            messagebox.showerror("Favourites", str(ex))

    def fav_open(self):
        favs = self._favs()
        if not favs:
            messagebox.showinfo("Favourites", "No favourites yet. Use Project > Add current seed to Favourites.")
            return
        w = tk.Toplevel(self.root)
        w.title("Favourites")
        w.configure(bg=BG)
        lb = tk.Listbox(w, width=60, height=12, bg=FIELD, fg=FG, selectbackground=SEL, highlightthickness=0)
        for f in favs:
            lb.insert("end", "%s | %s %s | %d bpm | seed %s" % (f.get("preset") or "-", f["key"], f["scale"], f["bpm"], f["seed"]))
        lb.pack(padx=8, pady=8)

        def load():
            k = lb.curselection()
            if not k:
                return
            f = favs[k[0]]
            if f.get("preset") in engine.PRESETS:
                self.apply_preset(f["preset"])
            self.key.set(f["key"])
            self.scale.set(f["scale"])
            self.bpm.set(f["bpm"])
            self.ext.set(f.get("ext", "Triads"))
            self.seed.set(f["seed"])
            old = self.lock.get()
            self.lock.set(True)
            self.go()
            self.lock.set(old)
            w.destroy()

        def delete():
            k = lb.curselection()
            if not k:
                return
            del favs[k[0]]
            with open(self.FAV_PATH, "w", encoding="utf-8") as fh:
                json.dump(favs, fh)
            lb.delete(k[0])

        bf = tk.Frame(w, bg=BG)
        bf.pack(pady=(0, 8))
        ttk.Button(bf, text="Load", command=load).pack(side="left", padx=4)
        ttk.Button(bf, text="Delete", command=delete).pack(side="left", padx=4)

    def style_save(self):
        if not self.flow_profile:
            messagebox.showinfo("Save style", "No learned style yet. Use Learn from MIDI first (or pick a Flow preset).")
            return
        path = filedialog.asksaveasfilename(title="Save style", defaultextension=".calmstyle",
                                            filetypes=[("CalmComposer style", "*.calmstyle")])
        if not path:
            return
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"flow": self.flow_profile, "scale": self.scale.get(), "bpm": int(self.bpm.get())}, f)
        self.status.config(text="Style saved: %s" % os.path.basename(path))

    def style_load(self):
        path = filedialog.askopenfilename(title="Load style", filetypes=[("CalmComposer style", "*.calmstyle")])
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                d = json.load(f)
            self.flow_profile = d["flow"]
        except Exception as ex:
            messagebox.showerror("Load style", "Could not load: %s" % ex)
            return
        self.scale.set(d.get("scale", "Major"))
        if d.get("bpm"):
            self.bpm.set(int(d["bpm"]))
        self.tv[0]["mode"].set("Flow")
        self.sync_track(0)
        self.go()

    def open_tree(self):
        t = getattr(self, "tree_win", None)
        if t is not None and t.alive:
            t.win.lift()
            return
        self.tree_win = chordtree.ChordTree(self)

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
        chords = [engine.Chord((root - r["key"]) % 12, q, -1 if b is None else (b - r["key"]) % 12)
                  for (root, q), b in zip(r["chords"], r["basses"])]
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
