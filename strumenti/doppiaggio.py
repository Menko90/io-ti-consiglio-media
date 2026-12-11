"""Doppia un cartone con voci gratuite (Kokoro e Piper, licenze Apache 2.0 / CC0), senza ElevenLabs.

Scrive <cartella>/voci/01.wav, 02.wav ... (una battuta per file, l'ultima è il finale di Lumo);
poi `python3 cartone.py <cartella> video` monta video-voce.mp4 con tempi e bocche sulla voce.

Casting scelto (11/12/2026): lei = Paola, lui = Nicola, Lumo = Sara calma (voce naturale, lenta,
nessun effetto di tono); secondo uomo = voce calda maschile (Nicola mescolato con una voce più profonda).

Uso: pip install kokoro-onnx piper-tts soundfile
     python3 doppiaggio.py <cartella>      (scarica i modelli in ~/.cache/voci al primo uso)
"""
import json, os, subprocess, sys, urllib.request

CACHE = os.path.expanduser("~/.cache/voci")
HF = "https://huggingface.co/rhasspy/piper-voices/resolve/main/it/it_IT"
KR = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
FILES = {
    "kokoro-v1.0.onnx": f"{KR}/kokoro-v1.0.onnx",
    "voices-v1.0.bin": f"{KR}/voices-v1.0.bin",
    "it_IT-paola-medium.onnx": f"{HF}/paola/medium/it_IT-paola-medium.onnx",
    "it_IT-paola-medium.onnx.json": f"{HF}/paola/medium/it_IT-paola-medium.onnx.json",
}

CAST = {  # personaggio -> (motore, voce)
    "lucia": ("piper", "it_IT-paola-medium"),
    "salvo": ("kokoro", "im_nicola"),
    "nino": ("kokoro", "im_nicola"),
    "tommy": ("kokoro", "calda_maschile"),
    "lumo": ("kokoro", "if_sara"),
}
SPEED = {"shout": 1.08, "worried": 1.0, "talk": 1.0, "calm": 0.9, "happy": 1.0}
SPOKEN = {  # come si pronuncia, se diverso dal fumetto (le virgole aiutano le voci)
    "E la pasta la cuocio pure col coperchio!": "E la pasta, la cuocio pure col coperchio!",
    "Allora è il contatore che corre di notte!": "Allora, è il contatore che corre di notte!",
}


def models():
    os.makedirs(CACHE, exist_ok=True)
    for name, url in FILES.items():
        p = os.path.join(CACHE, name)
        if not os.path.exists(p):
            print("scarico", name); urllib.request.urlretrieve(url, p)


WORDS = {"POS": "pos"}  # sigle che si leggono come parola, non lettera per lettera


def fix(w):
    core = w.strip("!?.,:;")
    if core in WORDS: return w.replace(core, WORDS[core])
    return w.capitalize() if w.isupper() and len(w) > 3 else w


def say(text):
    text = SPOKEN.get(text, text)
    # le parole tutte maiuscole («QUALE?!») si leggono come parole normali
    return " ".join(fix(w) for w in text.split())


def main():
    import soundfile as sf
    from kokoro_onnx import Kokoro
    models()
    kok = Kokoro(os.path.join(CACHE, "kokoro-v1.0.onnx"), os.path.join(CACHE, "voices-v1.0.bin"))
    folder = sys.argv[1]
    story = json.load(open(os.path.join(folder, "sorgente", "storia.json")))
    items = story["lines"] + [dict(story["cta"], who="lumo", mood="calm")]
    vd = os.path.join(folder, "voci"); os.makedirs(vd, exist_ok=True)
    for i, it in enumerate(items, 1):
        eng, voice = CAST[it["who"]]
        sp = 0.9 if it["who"] == "lumo" else SPEED.get(it.get("mood", "talk"), 1.0)
        raw, text = f"/tmp/doppiaggio_{i:02d}.wav", say(it["text"])
        if eng == "kokoro":
            if voice == "calda_maschile":
                voice = kok.get_voice_style("im_nicola") * 0.7 + kok.get_voice_style("am_michael") * 0.3
            s, sr = kok.create(text, voice=voice, speed=sp, lang="it"); sf.write(raw, s, sr)
        else:
            subprocess.run(["piper", "-m", os.path.join(CACHE, voice + ".onnx"), "-f", raw,
                            "--length-scale", f"{1 / sp:.3f}", "--", text], check=True, capture_output=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", raw, "-af", "loudnorm=I=-16:TP=-1.5",
                        "-ar", "44100", "-ac", "1", os.path.join(vd, f"{i:02d}.wav")], check=True)
        print(f"{i:02d} {it['who']:6s} {text}")


if __name__ == "__main__":
    main()
