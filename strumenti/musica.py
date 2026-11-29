"""Musica di sottofondo semplice e allegra, generata da zero (nessun campione esterno).
Uso: python3 musica.py <uscita.wav> <durata_s> [bpm]"""
import sys, wave
import numpy as np
SR = 44100
out, dur = sys.argv[1], float(sys.argv[2]); bpm = float(sys.argv[3]) if len(sys.argv) > 3 else 100
beat = 60 / bpm; n = int(SR * dur); mix = np.zeros(n)
def note(f, t0, length, vol, kind='pluck'):
    a = int(t0 * SR); b = min(n, a + int(length * SR))
    if a >= n: return
    tt = np.arange(b - a) / SR
    if kind == 'pluck': env = np.exp(-tt * 6.5); w = np.sin(2 * np.pi * f * tt) + 0.35 * np.sin(4 * np.pi * f * tt) + 0.12 * np.sin(6 * np.pi * f * tt)
    elif kind == 'bass': env = np.exp(-tt * 3.0); w = np.sin(2 * np.pi * f * tt) + 0.2 * np.sin(4 * np.pi * f * tt)
    else: env = np.minimum(1, tt / 0.6) * np.minimum(1, (length - tt) / 0.6).clip(0); w = np.sin(2 * np.pi * f * tt) + 0.5 * np.sin(2 * np.pi * f * 1.003 * tt)
    attack = np.minimum(1, tt / 0.004)
    mix[a:b] += vol * w * env * attack
mf = lambda m: 440 * 2 ** ((m - 69) / 12)
chords = [[60, 64, 67], [55, 59, 62], [57, 60, 64], [53, 57, 60]]  # Do, Sol, La-, Fa
bar = 4 * beat; t = 0.0; i = 0
while t < dur:
    ch = chords[i % 4]
    for k in range(8):
        tone = ch[[0, 1, 2, 1, 0, 2, 1, 2][k]] + 12
        note(mf(tone), t + k * beat / 2, 0.6, 0.22)
    note(mf(ch[0] - 24), t, beat * 1.6, 0.5, 'bass'); note(mf(ch[0] - 24), t + 2 * beat, beat * 1.6, 0.45, 'bass')
    for m in ch: note(mf(m), t, bar, 0.05, 'pad')
    for k in range(4):  # shaker sui controtempi
        a = int((t + k * beat + beat / 2) * SR); b = min(n, a + int(0.06 * SR))
        if a < n: mix[a:b] += 0.05 * np.random.randn(b - a) * np.exp(-np.arange(b - a) / SR * 60)
    t += bar; i += 1
mix /= np.max(np.abs(mix)) + 1e-9
fi, fo = int(0.4 * SR), int(1.8 * SR)
mix[:fi] *= np.linspace(0, 1, fi); mix[-fo:] *= np.linspace(1, 0, fo)
pcm = (mix * 0.8 * 32767).astype(np.int16)
with wave.open(out, 'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
print('ok', out)
