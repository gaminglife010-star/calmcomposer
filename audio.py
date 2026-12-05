"""CalmComposer audio renderer: turns the generated notes into a WAV file with a small
built-in synthesizer (no DAW, no soundfont). Good for demos, ideas and rough releases."""
import wave

import numpy as np

import engine

SR = 44100
MAX_MINUTES = 20


def _family(cfg):
    if cfg.mode == "Drums":
        return "drums"
    p = cfg.program
    if p < 8:
        return "piano"
    if p < 16:
        return "bell"
    if 24 <= p < 32 or p == 46:
        return "pluck"
    if 32 <= p < 40:
        return "bass"
    if 40 <= p < 56:
        return "strings"
    if p == 73:
        return "flute"
    if 80 <= p < 96:
        return "pad"
    return "piano"


def _gate(t, dur, rel):
    return np.where(t < dur, 1.0, np.exp(-(t - dur) / rel * 5.0))


def _note(fam, pitch, dur, vel, rng):
    f = 440.0 * 2 ** ((pitch - 69) / 12.0)
    amp = (vel / 127.0) ** 1.3 * 0.30
    if fam == "drums":
        n = int(0.5 * SR)
        t = np.arange(n) / SR
        if pitch == 36:
            fr = 45 + 80 * np.exp(-t * 28)
            ph = 2 * np.pi * np.cumsum(fr) / SR
            w = np.sin(ph) * np.exp(-t * 9)
            return w * amp * 2.2
        if pitch == 38:
            noise = rng.standard_normal(n)
            w = noise * np.exp(-t * 22) * 0.7 + np.sin(2 * np.pi * 190 * t) * np.exp(-t * 28) * 0.6
            return w * amp * 1.3
        n = int(0.12 * SR)
        t = np.arange(n) / SR
        noise = rng.standard_normal(n)
        hp = np.diff(noise, prepend=0.0)
        return hp * np.exp(-t * 60) * amp * 0.55
    rel = {"piano": 0.45, "bell": 0.6, "pluck": 0.3, "bass": 0.2, "strings": 0.7, "flute": 0.25, "pad": 1.2}[fam]
    n = int((dur + rel * 1.3) * SR) + 8
    t = np.arange(n) / SR
    g = _gate(t, dur, rel)
    w = np.zeros(n)
    if fam == "piano":
        hi = (pitch - 60) / 40.0
        for k in range(1, 9):
            a = 1.0 / k ** 1.25
            d = (0.9 + 0.55 * k) * (1.0 + 0.5 * hi)
            w += a * np.sin(2 * np.pi * f * k * (1 + 0.0003 * k * k) * t) * np.exp(-d * t)
        w *= np.minimum(1.0, t / 0.004)
        w *= 0.8 + 0.2 * np.exp(-t * 0.8)
    elif fam == "bell":
        for r, a, d in ((1, 1.0, 1.6), (2.76, 0.5, 2.8), (5.4, 0.25, 4.5), (8.9, 0.12, 6.0)):
            w += a * np.sin(2 * np.pi * f * r * t) * np.exp(-d * t)
        w *= np.minimum(1.0, t / 0.002)
    elif fam == "pluck":
        for k in range(1, 7):
            w += (1.0 / k ** 1.4) * np.sin(2 * np.pi * f * k * t) * np.exp(-(2.5 + 1.8 * k) * t)
        w *= np.minimum(1.0, t / 0.003)
    elif fam == "bass":
        w = (np.sin(2 * np.pi * f * t) + 0.45 * np.sin(4 * np.pi * f * t) * np.exp(-t * 3)
             + 0.15 * np.sin(6 * np.pi * f * t) * np.exp(-t * 5)) * np.exp(-t * 0.9)
        w *= np.minimum(1.0, t / 0.006)
        w *= 1.3
    elif fam in ("strings", "pad"):
        att = 0.28 if fam == "strings" else 0.7
        vib = 1 + 0.0025 * np.sin(2 * np.pi * 5.2 * t) * np.minimum(1.0, t / 0.8)
        for det in (-0.0035, 0.0, 0.0035):
            for k in range(1, 6 if fam == "strings" else 4):
                w += (1.0 / k ** (1.1 if fam == "strings" else 1.6)) * np.sin(
                    2 * np.pi * f * (1 + det) * k * t * vib + det * 90)
        w *= np.minimum(1.0, t / att) * 0.35
    else:  # flute
        w = np.sin(2 * np.pi * f * t * (1 + 0.003 * np.sin(2 * np.pi * 5 * t))) + 0.25 * np.sin(4 * np.pi * f * t)
        w += 0.02 * rng.standard_normal(n)
        w *= np.minimum(1.0, t / 0.08) * 0.8
    return w * g * amp


def _reverb(buf, wet, rng):
    n = int(2.2 * SR)
    t = np.arange(n) / SR
    out = np.empty_like(buf)
    block = 1 << 17
    size = 1 << 18
    for ch in range(2):
        ir = rng.standard_normal(n) * np.exp(-6.9 * t / 2.0)
        ir = np.convolve(ir, np.ones(4) / 4.0, mode="same")
        ir[: int(0.02 * SR)] = 0.0
        ir /= np.sqrt(np.sum(ir ** 2)) + 1e-9
        irf = np.fft.rfft(ir, size)
        res = np.zeros(len(buf) + n, dtype=np.float32)
        for a in range(0, len(buf), block):
            seg = buf[a:a + block, ch]
            y = np.fft.irfft(np.fft.rfft(seg, size) * irf, size)[: len(seg) + n - 1]
            res[a:a + len(y)] += y.astype(np.float32)
        out[:, ch] = res[: len(buf)] * 0.0 + res[: len(buf)]
    return buf + wet * out


def render(sections, st, tracks, master, path, progress=None):
    """Write a 16-bit stereo 44.1 kHz WAV. progress(fraction) is called now and then."""
    rng = np.random.default_rng(1)
    spb = 60.0 / st.bpm
    total_beats = sum(s.total_beats for s in sections)
    secs = total_beats * spb
    if secs > MAX_MINUTES * 60:
        raise ValueError("Audio export is limited to %d minutes. Choose a shorter Length." % MAX_MINUTES)
    tail = 3.0
    n = int((secs + tail) * SR) + SR
    buf = np.zeros((n, 2), dtype=np.float32)
    ok = engine.audible(tracks)
    cache = {}
    notes = []
    for ti, cfg in enumerate(tracks):
        if not ok[ti]:
            continue
        offset = 0.0
        for sec in sections:
            for nt in sec.notes[ti]:
                notes.append(((offset + nt.start) * spb, ti, nt))
            offset += sec.total_beats
    notes.sort(key=lambda x: x[0])
    for idx, (t0, ti, nt) in enumerate(notes):
        cfg = tracks[ti]
        fam = _family(cfg)
        vel = engine.eff_vel(nt.vel, cfg)
        dur = max(0.05, nt.dur * spb)
        if fam == "drums":
            key = (fam, nt.pitch, vel // 6)
        else:
            key = (fam, nt.pitch, round(dur * 20) / 20.0, vel // 6)
        w = cache.get(key)
        if w is None:
            w = _note(fam, nt.pitch, dur, (vel // 6) * 6 + 3, rng).astype(np.float32)
            cache[key] = w
        a = int(t0 * SR)
        m = min(len(w), n - a)
        if m <= 0:
            continue
        p = max(0, min(127, cfg.pan)) / 127.0
        buf[a:a + m, 0] += w[:m] * float(np.cos(p * np.pi / 2) * 1.414)
        buf[a:a + m, 1] += w[:m] * float(np.sin(p * np.pi / 2) * 1.414)
        if progress and idx % 200 == 0:
            progress(0.6 * idx / max(1, len(notes)))
    if progress:
        progress(0.65)
    buf = _reverb(buf, 0.22, rng)
    buf *= (master / 100.0)
    peak = float(np.max(np.abs(buf))) or 1.0
    buf *= 0.89 / peak
    if progress:
        progress(0.9)
    # trim trailing silence (keep the reverb tail)
    end = int((secs + tail) * SR)
    data = (buf[:end] * 32767.0).astype("<i2")
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(data.tobytes())
    if progress:
        progress(1.0)
    return secs + tail
