"""Make the theme's short sound effects as WAV files (original, synthesized here; standard library only).

  python tools/make_sounds.py web/themes/primetime/sounds

Nothing is played. Each sound is a few simple tones with a soft attack and decay.
"""
from __future__ import annotations

import math
import os
import struct
import sys
import wave

RATE = 22050


def tone(freq, dur, vol=0.5, harm=(1.0, 0.3, 0.12), attack=0.005, decay=None, slide_to=None):
    n = int(RATE * dur)
    out = []
    phase = 0.0
    for i in range(n):
        t = i / RATE
        f = freq if slide_to is None else freq + (slide_to - freq) * (i / n)
        phase += 2 * math.pi * f / RATE
        s = sum(a * math.sin(phase * (k + 1)) for k, a in enumerate(harm))
        env = min(1.0, t / attack) if attack else 1.0
        if decay:
            env *= math.exp(-t / decay)
        env *= min(1.0, (dur - t) / 0.01)          # no click at the end
        out.append(vol * env * s / sum(harm))
    return out


def silence(dur):
    return [0.0] * int(RATE * dur)


def mix(*parts):
    n = max(len(p) for p in parts)
    return [sum(p[i] for p in parts if i < len(p)) for i in range(n)]


def save(path, samples):
    peak = max(1e-9, max(abs(s) for s in samples))
    k = 0.9 / peak if peak > 0.9 else 1.0
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, s * k)) * 32767)) for s in samples))


def sounds():
    return {
        # a bright brass-like stab: someone buzzed in
        "buzz": mix(tone(392, 0.45, 0.5, (1, .6, .45, .3, .2), decay=0.25),
                    tone(587, 0.45, 0.35, (1, .5, .3), decay=0.25)),
        # rising major arpeggio: right answer
        "right": tone(523, 0.12, .5, decay=.2) + tone(659, 0.12, .5, decay=.2) + tone(784, 0.12, .5, decay=.2)
        + tone(1047, 0.45, .55, decay=.3),
        # two falling low tones: wrong answer
        "wrong": tone(311, 0.22, .55, (1, .5, .3), decay=.3) + silence(0.04)
        + tone(233, 0.45, .55, (1, .5, .3), decay=.35, slide_to=196),
        # soft wood-like tick for the last seconds of a countdown
        "tick": tone(1400, 0.05, .4, (1, .2), decay=.015),
        # three short beeps: time is up
        "timeup": tone(880, 0.12, .45, decay=.1) + silence(.06) + tone(880, 0.12, .45, decay=.1) + silence(.06)
        + tone(660, 0.35, .5, decay=.2),
        # shimmering chord: answer revealed
        "reveal": mix(tone(523, .7, .3, decay=.4), tone(659, .7, .3, decay=.4), tone(784, .7, .3, decay=.4),
                      silence(.05) + tone(1568, .5, .15, (1,), decay=.2)),
        # quick upward blip: a player joined
        "join": tone(660, 0.16, .45, (1, .3), decay=.12, slide_to=990),
    }


def main(argv):
    out = argv[1] if len(argv) > 1 else os.path.join("web", "themes", "primetime", "sounds")
    os.makedirs(out, exist_ok=True)
    for name, samples in sounds().items():
        save(os.path.join(out, name + ".wav"), samples)
        print(f"{name}.wav  {len(samples) / RATE:.2f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
