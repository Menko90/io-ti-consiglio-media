"""Costruisce un cartone «io ti consiglio» v3 da una cartella con:
  sorgente/storia.json   la storia (battute, personaggi, umore, pose, inquadrature)
  sorgente/video.html    la scena (sfondo, oggetti) che carica base.js, personaggi2.js, dati.js, cartone3.js
  voci/                  (facoltativa) le voci ElevenLabs:
      <personaggio>.mp3  un file per personaggio con TUTTE le sue battute in ordine, separate da pause
                         (si taglia sulle pause più lunghe: servono pause tra battute più lunghe di quelle interne)
      oppure 01.mp3, 02.mp3 ...  un file per battuta, numerato come nel copione (fine = battuta finale di Lumo)
      oppure UN SOLO file (nome qualsiasi) con tutte le battute in ordine: si taglia sulle pause e sulla lunghezza
                         dei testi; se è la stessa voce per tutti, ogni personaggio prende un tono diverso (PITCH,
                         disattivabile con "pitch": false in storia.json)

Uso:
  python3 cartone.py <cartella> copione      -> scrive copione.txt (testi da incollare su ElevenLabs)
  python3 cartone.py <cartella> prova t1 t2  -> fotogrammi di prova in <cartella>/prova
  python3 cartone.py <cartella> video        -> video.mp4 (+ cover.jpg). Con le voci: tempi e bocche seguono la voce.
"""
import glob, json, os, re, subprocess, sys, wave
import numpy as np

SR = 44100
HERE = os.path.dirname(os.path.abspath(__file__))
NOMI = {'salvo': 'Salvo', 'lucia': 'Lucia', 'tommy': 'Tommy', 'nino': 'Nino', 'lumo': 'Lumo (la lampadina)'}


def load_audio(path):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', str(SR), '-f', 's16le', '-'], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


def speech_regions(x):
    hop = int(SR * 0.01)
    n = len(x) // hop
    e = np.sqrt(np.mean(x[:n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    db = 20 * np.log10(e)
    on = db > (np.max(db) - 38)
    regs, start = [], None
    for i, v in enumerate(on):
        if v and start is None: start = i
        if not v and start is not None: regs.append([start, i]); start = None
    if start is not None: regs.append([start, n])
    # toglie i clic brevissimi
    regs = [r for r in regs if r[1] - r[0] >= 6]
    return [[a * hop, b * hop] for a, b in regs]


def plan_cuts(regs, weights):
    """Sceglie len(weights)-1 pause tra le parti parlate: lunghe e vicine a dove il testo fa prevedere il cambio."""
    n = len(weights)
    gaps = [((regs[i][1] + regs[i + 1][0]) / 2 / SR, (regs[i + 1][0] - regs[i][1]) / SR) for i in range(len(regs) - 1)]
    t0, t1 = regs[0][0] / SR, regs[-1][1] / SR
    exp = t0 + (t1 - t0) * np.cumsum(weights)[:-1] / np.sum(weights)
    sigma = max(0.5, 0.25 * (t1 - t0) / n)
    G, K, INF = len(gaps), n - 1, 1e18
    cost = np.full((K, G), INF); back = np.zeros((K, G), int)
    c = lambda k, g: ((gaps[g][0] - exp[k]) / sigma) ** 2 - 15 * min(gaps[g][1], 2.0)
    for g in range(G): cost[0, g] = c(0, g)
    for k in range(1, K):
        best, arg = INF, -1
        for g in range(G):
            if g >= 1 and cost[k - 1, g - 1] < best: best, arg = cost[k - 1, g - 1], g - 1
            if arg >= 0: cost[k, g] = best + c(k, g); back[k, g] = arg
    g = int(np.argmin(cost[K - 1])); cuts = [g]
    for k in range(K - 1, 0, -1): g = int(back[k, g]); cuts.append(g)
    return sorted(cuts)


def split_lines(x, texts):
    """Divide un file nelle battute `texts` (in ordine). Se le pause tra battute sono nettamente più lunghe
    di quelle interne taglia sulle più lunghe; altrimenti usa anche la lunghezza dei testi per capire dove tagliare."""
    k = len(texts)
    regs = speech_regions(x)
    if len(regs) < k:
        raise SystemExit(f'trovate solo {len(regs)} parti parlate, ne servono {k}: allunga le pause tra le battute')
    if k == 1: cuts = []
    else:
        L = [regs[i + 1][0] - regs[i][1] for i in range(len(regs) - 1)]
        order = sorted(range(len(L)), key=lambda i: L[i], reverse=True)
        # pause «nette» solo se lunghe (il segno di pausa è stato rispettato), altrimenti decide anche il testo
        clear = len(L) == k - 1 or (L[order[k - 2]] >= 0.8 * SR and L[order[k - 2]] >= 1.35 * L[order[k - 1]])
        cuts = sorted(order[:k - 1]) if clear else plan_cuts(regs, [len(t) + 4 for t in texts])
        print('taglio', 'sulle pause più lunghe' if clear else 'con pause e lunghezza dei testi')
    out, a = [], 0
    for c in cuts + [len(regs) - 1]:
        out.append([regs[a][0], regs[c][1]]); a = c + 1
    pad = int(0.04 * SR)
    segs = [x[max(0, s - pad):min(len(x), e + pad)] for s, e in out]
    for t, sg in zip(texts, segs): print(f'  {len(sg) / SR:5.2f} s  {t}')
    return segs


# un'unica voce per tutti: ogni personaggio prende un tono diverso (semitoni). Lumo resta la voce originale del brand.
PITCH = {'lumo': 0, 'salvo': -2.5, 'nino': -4, 'tommy': 4, 'lucia': 5.5}


def pitch(seg, semis):
    if not semis: return seg
    tmp = '/tmp/_pitch_in.wav'; write_wav(tmp, seg)
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', tmp, '-af', f'rubberband=pitch={2 ** (semis / 12):.4f}', '-ac', '1', '-ar', str(SR), '-f', 's16le', '-'], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


def envelope(seg):
    hop = SR // 30
    n = int(np.ceil(len(seg) / hop))
    env = np.array([np.sqrt(np.mean(seg[i * hop:(i + 1) * hop] ** 2) + 1e-12) for i in range(n)])
    env = env / (np.percentile(env, 95) + 1e-9)
    env = np.clip(env, 0, 1)
    env[env < 0.08] = 0
    return [round(float(v), 2) for v in env]


def voices(folder, story):
    """Restituisce un segmento audio per ogni battuta (storia + finale), oppure None."""
    vd = os.path.join(folder, 'voci')
    if not os.path.isdir(vd): return None
    items = story['lines'] + [dict(story['cta'], who='lumo')]
    files = sorted(glob.glob(os.path.join(vd, '*')))
    numbered = [f for f in files if re.match(r'^\d+\.', os.path.basename(f))]
    segs = [None] * len(items)
    if numbered:
        for f in numbered:
            i = int(os.path.basename(f).split('.')[0]) - 1
            if 0 <= i < len(items):
                x = load_audio(f); r = speech_regions(x)
                segs[i] = x[max(0, r[0][0] - 1800):min(len(x), r[-1][1] + 1800)]
    else:
        named = {who: [p for p in files if os.path.basename(p).lower().startswith(who)] for who in set(it['who'] for it in items)}
        others = [p for p in files if not any(p in v for v in named.values())]
        if not any(named.values()) and len(others) == 1:
            # un unico file con tutte le battute in ordine (anche dette dalla stessa voce)
            print('un unico file per tutte le battute:', os.path.basename(others[0]))
            segs = split_lines(load_audio(others[0]), [it['text'] for it in items])
            fx = story.get('pitch', PITCH)
            if fx: segs = [pitch(sg, fx.get(it['who'], 0)) for sg, it in zip(segs, items)]
        else:
            for who, f in named.items():
                if not f: continue
                idx = [i for i, it in enumerate(items) if it['who'] == who]
                for i, sg in zip(idx, split_lines(load_audio(f[0]), [items[i]['text'] for i in idx])): segs[i] = sg
    missing = [i + 1 for i, s in enumerate(segs) if s is None]
    if missing: print('ATTENZIONE: manca la voce delle battute', missing, '(uso i tempi stimati)')
    return segs


def estimate(text, mood):
    return round(0.45 + len(text) * (0.058 if mood == 'shout' else 0.066), 2)


def timing(story, segs):
    t = story.get('pre', 0.3)
    lines = []
    for i, ln in enumerate(story['lines']):
        seg = segs[i] if segs else None
        d = len(seg) / SR if seg is not None else estimate(ln['text'], ln.get('mood'))
        lines.append({'s': round(t, 3), 'd': round(d, 3), 'env': envelope(seg) if seg is not None else None})
        t += d + ln.get('gap', story.get('gap', 0.3))
    end = t + story.get('hold', 0.5)
    seg = segs[-1] if segs else None
    d = len(seg) / SR if seg is not None else estimate(story['cta']['text'], 'talk')
    cta = {'s': round(end + 0.55, 3), 'd': round(d, 3), 'env': envelope(seg) if seg is not None else None}
    total = cta['s'] + d + 2.2
    return {'lines': lines, 'cta': cta, 'end': round(end, 3), 'total': round(total, 2)}


def tone(f0, f1, dur, vol, kind='sine'):
    tt = np.arange(int(dur * SR)) / SR
    f = np.linspace(f0, f1, len(tt)); ph = 2 * np.pi * np.cumsum(f) / SR
    if kind == 'noise': w = np.random.randn(len(tt))
    else: w = np.sin(ph)
    return vol * w * np.exp(-tt / (dur / 4)) * np.minimum(1, tt / 0.003)


def sfx_track(story, T, n):
    out = np.zeros(n)
    def add(sig, t):
        a = int(t * SR); b = min(n, a + len(sig))
        if a < n: out[a:b] += sig[:b - a]
    for i, ln in enumerate(story['lines']):
        s = T['lines'][i]['s']
        add(tone(900, 1400, 0.09, 0.22), s)                       # pop del fumetto
        if ln.get('mood') == 'shout':
            wh = np.convolve(tone(0, 0, 0.32, 0.18, 'noise'), np.ones(40) / 40, 'same')
            add(wh, s - 0.12)                                      # whoosh dello zoom
    for i, ln in enumerate(story['lines']):
        if ln['who'] == 'lumo':
            s = T['lines'][i]['s'] - 0.9
            add(tone(300, 900, 0.35, 0.28), s); add(tone(500, 180, 0.4, 0.2), s + 0.45)  # spunta + boing
            for k in range(6): add(tone(2200 + k * 300, 2600 + k * 300, 0.12, 0.06), s + 0.35 + k * 0.07)  # scintille
            break
    add(np.convolve(tone(0, 0, 0.45, 0.2, 'noise'), np.ones(60) / 60, 'same'), T['end'] - 0.4)
    return out


def write_wav(path, x):
    pcm = (np.clip(x, -1, 1) * 32767).astype(np.int16)
    with wave.open(path, 'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())


def build_audio(folder, story, T, segs):
    n = int(T['total'] * SR)
    tmp = os.path.join(folder, 'audio'); os.makedirs(tmp, exist_ok=True)
    mpath = os.path.join(tmp, 'musica.wav')
    subprocess.run([sys.executable, '-I', os.path.join(HERE, 'musica.py'), mpath, str(T['total']), str(story.get('bpm', 104))], check=True, capture_output=True)
    with wave.open(mpath) as w: music = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    music = np.pad(music, (0, max(0, n - len(music))))[:n]
    voice = np.zeros(n)
    if segs:
        allseg = T['lines'] + [T['cta']]
        for seg, tm in zip(segs, allseg):
            if seg is None: continue
            a = int(tm['s'] * SR); b = min(n, a + len(seg)); voice[a:b] += seg[:b - a]
        pk = np.max(np.abs(voice)) + 1e-9; voice = voice / pk * 0.89
    # la musica si abbassa quando qualcuno parla
    k = int(0.25 * SR)
    duck = np.convolve((np.abs(voice) > 0.02).astype(float), np.ones(k) / k, 'same')
    mvol = (0.30 if segs else 0.42) * (1 - 0.6 * np.clip(duck * 3, 0, 1))
    mixed = music * mvol + voice + sfx_track(story, T, n)
    mixed /= max(1.0, np.max(np.abs(mixed)) / 0.97)
    path = os.path.join(tmp, 'mix.wav'); write_wav(path, mixed)
    return path


def write_data(folder, story, T):
    with open(os.path.join(folder, 'sorgente', 'dati.js'), 'w') as f:
        f.write('const STORY = ' + json.dumps(story, ensure_ascii=False) + ';\nconst TIMING = ' + json.dumps(T) + ';\n')


def copione(folder, story):
    items = story['lines'] + [dict(story['cta'], who='lumo', mood='talk')]
    out = ['COPIONE PER ELEVENLABS — ' + ' / '.join(story['title']), '',
           'Un file per personaggio. Incolla le battute così come sono, nell\'ordine.',
           'Tra una battuta e l\'altra lascia il segno di pausa <break time="1.5s" /> (già messo qui sotto).',
           'Se la tua voce non rispetta la pausa, genera invece un file per battuta e chiamalo col numero (01, 02...).', '']
    for who in dict.fromkeys(it['who'] for it in items):
        out.append(f'=== {NOMI.get(who, who)} — file «{who}.mp3» ===')
        idx = [i for i, it in enumerate(items) if it['who'] == who]
        tono = {'shout': 'urlando, esasperato', 'calm': 'calmo, un po\' saccente', 'worried': 'preoccupato', 'talk': 'normale', 'happy': 'contento'}
        for j, i in enumerate(idx):
            it = items[i]
            out.append(f'[{i + 1:02d} · {tono.get(it.get("mood", "talk"), "normale")}] {it["text"]}')
        out.append('Testo da incollare:')
        out.append(' <break time="1.5s" /> '.join(items[i]['text'] for i in idx))
        out.append('')
    out += ['=== IN ALTERNATIVA: UN SOLO AUDIO, tutte le battute in ordine, anche con una voce sola ===',
            'Va bene la voce che usi sempre: i personaggi li differenzio io cambiando il tono a ciascuno.',
            'Testo da incollare:',
            ' <break time="1.5s" /> '.join(it['text'] for it in items), '']
    p = os.path.join(folder, 'copione.txt'); open(p, 'w').write('\n'.join(out)); print(p)


def main():
    folder, mode = os.path.abspath(sys.argv[1]), sys.argv[2]
    story = json.load(open(os.path.join(folder, 'sorgente', 'storia.json')))
    if mode == 'copione': copione(folder, story); return
    segs = voices(folder, story) if mode == 'video' else None
    T = timing(story, segs)
    write_data(folder, story, T)
    page = os.path.join(folder, 'sorgente', 'video.html')
    if mode == 'prova':
        subprocess.run([sys.executable, os.path.join(HERE, 'render.py'), 'test', page, os.path.join(folder, 'prova')] + sys.argv[3:], check=True)
        print('durata', T['total'], 'scheda finale a', T['end']); return
    frames = os.path.join('/tmp', 'frames_' + os.path.basename(folder))
    subprocess.run(['rm', '-rf', frames]);
    subprocess.run([sys.executable, os.path.join(HERE, 'render.py'), 'all', page, frames, str(T['total']), '30'], check=True)
    audio = build_audio(folder, story, T, segs)
    name = 'video-voce.mp4' if segs else 'video.mp4'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-framerate', '30', '-i', os.path.join(frames, '%04d.jpg'), '-i', audio,
                    '-c:v', 'libx264', '-preset', 'medium', '-pix_fmt', 'yuv420p', '-crf', '18', '-c:a', 'aac', '-b:a', '192k',
                    '-shortest', '-movflags', '+faststart', os.path.join(folder, name)], check=True)
    subprocess.run(['cp', os.path.join(frames, '0003.jpg'), os.path.join(folder, 'cover.jpg')])
    print(os.path.join(folder, name), T['total'], 's')


if __name__ == '__main__':
    main()
