"""Voci gratuite e automatiche per i cartoni (Kokoro, licenza Apache 2.0: uso commerciale consentito).

Uso:  python3 voci_gratis.py <cartella-cartone>
Scrive <cartella>/voci/01.wav, 02.wav ... (una battuta per file, nell'ordine di storia.json, ultima = frase finale di Lumo).
Poi: python3 cartone.py <cartella> video  -> video-voce.mp4 con bocche e tempi sulle voci.

Serve la rete verso huggingface.co (e *.hf.co): al primo uso scarica il modello (~90 MB) in ~/.cache/kokoro.
Pacchetti: pip install --break-system-packages kokoro-onnx soundfile
Kokoro in italiano ha 2 voci (if_sara, im_nicola): i personaggi si distinguono con tono (semitoni) e velocità.
"""
import json, os, subprocess, sys, urllib.request
import numpy as np

CACHE = os.path.expanduser('~/.cache/kokoro')
BASE = 'https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX/resolve/main'
# personaggio: (voce, semitoni, velocità)
VOCI = {
    'salvo': ('im_nicola', -2.0, 1.0),
    'nino':  ('im_nicola', -3.5, 0.92),
    'tommy': ('im_nicola', 3.5, 1.08),
    'lucia': ('if_sara', 0.0, 1.0),
    'lumo':  ('if_sara', 2.5, 1.0),
}


def scarica():
    os.makedirs(CACHE, exist_ok=True)
    files = {'model.onnx': BASE + '/onnx/model_quantized.onnx'}
    for v in ('if_sara', 'im_nicola'): files[v + '.bin'] = f'{BASE}/voices/{v}.bin'
    for name, url in files.items():
        p = os.path.join(CACHE, name)
        if not os.path.exists(p) or os.path.getsize(p) < 1000: urllib.request.urlretrieve(url, p)
    vp = os.path.join(CACHE, 'voices.bin')
    if not os.path.exists(vp):
        v = {k: np.fromfile(os.path.join(CACHE, k + '.bin'), dtype=np.float32).reshape(-1, 1, 256) for k in ('if_sara', 'im_nicola')}
        with open(vp, 'wb') as f: np.savez(f, **v)
    return os.path.join(CACHE, 'model.onnx'), vp


def main():
    import soundfile as sf
    from kokoro_onnx import Kokoro
    folder = os.path.abspath(sys.argv[1])
    story = json.load(open(os.path.join(folder, 'sorgente', 'storia.json')))
    voci = dict(VOCI, **story.get('voci', {}))
    k = Kokoro(*scarica())
    items = story['lines'] + [dict(story['cta'], who='lumo', mood='talk')]
    out = os.path.join(folder, 'voci'); os.makedirs(out, exist_ok=True)
    for f in os.listdir(out): os.remove(os.path.join(out, f))
    for i, it in enumerate(items):
        voice, semis, speed = voci.get(it['who'], ('im_nicola', 0, 1.0))
        if it.get('mood') == 'shout': speed *= 1.06
        text = it['text'].replace('’', "'")
        if text.isupper(): text = text.capitalize()          # «DOVE?!» letto come parola, non come sigla
        a, sr = k.create(text, voice=voice, speed=speed, lang='it')
        tmp = os.path.join(out, f'_{i:02d}.wav'); sf.write(tmp, a, sr)
        dst = os.path.join(out, f'{i + 1:02d}.wav')
        af = f'rubberband=pitch={2 ** (semis / 12):.4f}' if semis else 'anull'
        if it.get('mood') == 'shout': af += ',volume=1.6'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', tmp, '-af', af, '-ar', '44100', dst], check=True)
        os.remove(tmp)
        print(f'{i + 1:02d} {it["who"]:6s} {len(a) / sr:4.1f}s  {it["text"]}')


if __name__ == '__main__':
    main()
