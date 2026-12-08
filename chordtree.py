"""Chord Tree pop-up for CalmComposer: pick chords from a tree of the key, hear them, see the
notes on a piano, and apply the progression to the song."""
import math
import time
import tkinter as tk
from tkinter import ttk

import engine

BG, PANEL, FIELD, FG, MUTED, SEL = "#0d0d0d", "#171717", "#242424", "#e8e8e8", "#808080", "#2680e8"

MAJOR_TXT = {
    0: "home - the chord everything comes back to",
    1: "gentle, leads toward the 5th chord",
    2: "soft and dreamy, a close cousin of home",
    3: "warm and open - a step away from home",
    4: "tension - it wants to go home",
    5: "sweet-sad, the 'relative minor'",
    6: "tense and unsettled, leans back to home",
}
MINOR_TXT = {
    0: "home - the minor chord everything returns to",
    1: "tense, a little unsettled",
    2: "brighter - the 'relative major'",
    3: "dark and sad, a step away from home",
    4: "soft minor 5th - gentle pull home",
    5: "warm and hopeful, one step down",
    6: "open, wide, one step down from home",
}
EXTRA_TXT = "major 5th - its raised note pulls strongly home"
ANGLES = {2: 90, 6: 30, 5: -30, 4: -90, 3: -150, 1: 150}


NUM_SUFFIX = {"": "", "m": "", "dim": "\u00b0", "aug": "+", "7": "7", "maj7": "maj7", "m7": "7",
              "m7b5": "\u00f87", "dim7": "\u00b07", "6": "6", "m6": "6", "add9": "add9", "madd9": "add9",
              "sus2": "sus2", "sus4": "sus4"}


def numeral(d, ch):
    r = engine.ROMAN[d]
    if ch.q in ("m", "m6", "m7", "madd9", "m7b5") or ch.q.startswith("dim"):
        r = r.lower()
    return r + NUM_SUFFIX.get(ch.q, "")


class ChordTree:
    def __init__(self, app):
        self.app = app
        self.win = tk.Toplevel(app.root)
        self.win.title("Chord Tree")
        self.win.geometry("620x860")
        self.win.configure(bg=BG)
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.alive = True
        self.sel_chord = None
        self.prog = []
        self.nodes = []       # (x, y, chord, label, numeral, text)
        self.last_play = None
        self.fresh = True

        tk.Label(self.win, text="The Chord Tree", bg=BG, fg="#8ea6ff", font=("Segoe UI", 22, "bold")).pack(pady=(10, 0))
        self.sub = tk.Label(self.win, text="", bg=BG, fg=MUTED)
        self.sub.pack()
        self.cv = tk.Canvas(self.win, bg=BG, highlightthickness=0, height=440)
        self.cv.pack(fill="x", padx=10)
        self.cv.bind("<Button-1>", self.click_tree)
        self.strip = tk.Frame(self.win, bg=BG)
        self.strip.pack(fill="x", padx=14, pady=(4, 2))
        self.note = tk.Label(self.win, text="Click a chord in the tree to hear it and add it to the progression.",
                             bg=BG, fg="#9fd8c4", font=("Segoe UI", 11), wraplength=580)
        self.note.pack(pady=4)
        self.kb = tk.Canvas(self.win, bg=BG, highlightthickness=0, height=120)
        self.kb.pack(fill="x", padx=14, pady=4)
        row = tk.Frame(self.win, bg=BG)
        row.pack(pady=8)
        ttk.Button(row, text="Apply to song", command=self.apply).pack(side="left", padx=6)
        ttk.Button(row, text="Clear", command=self.clear).pack(side="left", padx=6)
        ttk.Button(row, text="Use current song chords", command=self.load_current).pack(side="left", padx=6)
        ttk.Button(row, text="Close", command=self.close).pack(side="left", padx=6)
        tk.Label(self.win, text="Click a chord in the strip above to remove it.", bg=BG, fg=MUTED).pack()
        self.load_current()
        self.poll()

    # ---- helpers ---------------------------------------------------------------
    def st(self):
        return self.app.settings()

    def minor_like(self):
        return engine.degree_chord(self.st(), 0, False).q == "m"   # tonic quality (triad is enough)

    def build_nodes(self, w, h):
        st = self.st()
        cx, cy = w / 2.0, 200
        r = 140
        txts = MINOR_TXT if self.minor_like() else MAJOR_TXT
        self.nodes = []
        sev = bool(st.sevenths)
        big, small = (36, 28) if sev else (30, 22)
        tonic = engine.degree_chord(st, 0, sev)
        self.nodes.append((cx, cy, tonic, engine.chord_label(st, tonic), numeral(0, tonic), txts[0], big))
        for d, ang in ANGLES.items():
            ch = engine.degree_chord(st, d, sev)
            x = cx + r * math.cos(math.radians(ang))
            y = cy - r * math.sin(math.radians(ang))
            self.nodes.append((x, y, ch, engine.chord_label(st, ch), numeral(d, ch), txts[d], small))
        if self.minor_like():
            ex = engine.Chord(7, "7" if sev else "")
            self.nodes.append((cx, cy + r + 62, ex, engine.chord_label(st, ex), "V7" if sev else "V", EXTRA_TXT,
                               small - 2))

    def node_for(self, chord):
        for n in self.nodes:
            if n[2].root == chord.root and n[2].q == chord.q:
                return n
        return None

    # ---- drawing ---------------------------------------------------------------
    def draw(self, playing=None):
        c = self.cv
        c.delete("all")
        w = max(300, c.winfo_width())
        self.build_nodes(w, 440)
        st = self.st()
        self.sub.config(text="chords of %s %s" % (engine.CHORD_NAMES[st.key], st.scale))
        tonic = self.nodes[0]
        for n in self.nodes[1:]:
            c.create_line(tonic[0], tonic[1], n[0], n[1], fill="#2a3a4a", width=2)
        # progression path
        pts = []
        for ch in self.prog:
            nd = self.node_for(ch)
            if nd:
                pts.append(nd)
        for a, b in zip(pts, pts[1:]):
            c.create_line(a[0], a[1], b[0], b[1], fill="#3fb89a", width=3, smooth=True)
        used = set((p[2].root, p[2].q) for p in pts)
        for x, y, ch, label, num, txt, rad in self.nodes:
            key = (ch.root, ch.q)
            glow = playing is not None and key == (playing.root, playing.q)
            sel = self.sel_chord is not None and key == (self.sel_chord.root, self.sel_chord.q)
            if glow or sel:
                c.create_oval(x - rad - 8, y - rad - 8, x + rad + 8, y + rad + 8, fill="#16384f" if not glow else "#1d5d86", outline="")
            fill = "#ffffff" if glow else ("#3b6f8f" if key in used else "#1a2230")
            outline = "#8cc2ff" if (glow or sel) else ("#3fb89a" if key in used else "#2f3b4f")
            c.create_oval(x - rad, y - rad, x + rad, y + rad, fill=fill, outline=outline, width=2)
            c.create_text(x, y - 3, text=label, fill="#101010" if glow else FG, font=("Segoe UI", 13 if rad > 21 else 11, "bold"))
            c.create_text(x, y + 12, text=num, fill="#555555" if glow else MUTED, font=("Segoe UI", 8))

    def click_tree(self, e):
        for x, y, ch, label, num, txt, rad in self.nodes:
            if (e.x - x) ** 2 + (e.y - y) ** 2 <= (rad + 4) ** 2:
                self.sel_chord = ch
                if self.fresh:
                    self.prog, self.fresh = [], False
                if len(self.prog) < 16:
                    self.prog.append(ch)
                self.note.config(text="%s  (%s)  -  %s" % (label, num, txt))
                self.preview(ch)
                self.draw()
                self.draw_strip()
                self.draw_keys(ch)
                return

    def preview(self, ch):
        app = self.app
        if not app.midi.ok:
            return
        ti = next((i for i, t in enumerate(app.tracks) if t.mode in ("Ballad", "Chord", "Pad")), 0)
        cfg = app.tracks[ti]
        chn = engine.channel_of(ti, cfg)
        app.midi.send(0xC0 | chn, cfg.program, 0)
        base = 48 + 12 * (1 if cfg.octave >= 4 else 0)
        pitches = engine.voicing(self.st(), ch, base, False, 0)
        for p in pitches:
            app.midi.send(0x90 | chn, p, 72)
        self.win.after(900, lambda: [app.midi.send(0x80 | chn, p, 0) for p in pitches])

    def draw_strip(self):
        for wdg in self.strip.winfo_children():
            wdg.destroy()
        st = self.st()
        for i, ch in enumerate(self.prog):
            b = tk.Button(self.strip, text=engine.chord_label(st, ch), bg="#2a6f5d", fg="#ffffff", relief="flat",
                          bd=0, width=6, font=("Segoe UI", 10, "bold"), activebackground="#3a8f7a",
                          command=lambda i=i: self.remove(i))
            b.grid(row=i // 8, column=i % 8, padx=2, pady=2)

    def remove(self, i):
        if 0 <= i < len(self.prog):
            del self.prog[i]
            self.draw()
            self.draw_strip()

    def draw_keys(self, ch=None):
        k = self.kb
        k.delete("all")
        w = max(300, k.winfo_width())
        lo, hi = 48, 84
        whites = [p for p in range(lo, hi + 1) if p % 12 not in (1, 3, 6, 8, 10)]
        kw = (w - 4) / float(len(whites))
        lit = set(engine.voicing(self.st(), ch, 60, False, 0)) if ch is not None else set()
        pos = {}
        for i, p in enumerate(whites):
            x = 2 + i * kw
            pos[p] = x
            k.create_rectangle(x, 4, x + kw - 1, 112, fill="#4fd1ae" if p in lit else "#e6e8ee", outline="#222222")
            if p % 12 == 0:
                k.create_text(x + kw / 2, 100, text="C%d" % (p // 12 - 2), fill="#333333", font=("Segoe UI", 7, "bold"))
        for p in range(lo, hi + 1):
            if p % 12 in (1, 3, 6, 8, 10):
                x = pos[p - 1] + kw * 0.65
                k.create_rectangle(x, 4, x + kw * 0.7, 70, fill="#4fd1ae" if p in lit else "#111111", outline="#000000")

    # ---- progression -------------------------------------------------------------
    def load_current(self):
        sec = self.app.current()
        self.prog = list(sec.chords) if sec is not None else []
        self.fresh = True
        self.draw()
        self.draw_strip()
        self.draw_keys(None)

    def clear(self):
        self.prog, self.fresh = [], False
        self.draw()
        self.draw_strip()

    def apply(self):
        if not self.prog:
            return
        n = len(self.prog)
        bars = next((b for b in (4, 8, 16, 32) if b >= n), 32)
        self.app.bars.set(bars)
        self.app._use_chords(list(self.prog), bars, "Chord Tree: %d chords applied" % n)
        self.win.after(150, self.draw)

    # ---- live highlight while the song plays ---------------------------------------
    def playing_chord(self):
        app = self.app
        if not (app.is_playing() and app.play_ranges):
            return None
        total = app.play_ranges[-1][1]
        pos = (time.perf_counter() - app.t0) % total
        st = self.st()
        beats = pos * st.bpm / 60.0
        if app.play_full and app.full:
            secs = list(app.full)
        else:
            secs = [app.sections[k] for k in app.play_idx]
        acc = 0.0
        for sec in secs:
            if beats < acc + sec.total_beats:
                bar = int((beats - acc) // sec.bpb)
                return sec.chords[min(bar, len(sec.chords) - 1)]
            acc += sec.total_beats
        return None

    def poll(self):
        if not self.alive:
            return
        sev = bool(self.st().sevenths)
        if sev != getattr(self, "last_sev", sev):
            self.last_sev = sev
            self.draw()
        self.last_sev = sev
        ch = self.playing_chord()
        key = (ch.root, ch.q) if ch is not None else None
        if key != self.last_play:
            self.last_play = key
            self.draw(ch)
            if ch is not None:
                self.draw_keys(ch)
                nd = self.node_for(ch)
                if nd:
                    self.note.config(text="%s  (%s)  -  %s" % (nd[3], nd[4], nd[5]))
        self.win.after(80, self.poll)

    def close(self):
        self.alive = False
        self.win.destroy()
