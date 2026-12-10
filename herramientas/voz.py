#!/usr/bin/env python3
# Voz en off: python3 voz.py spec.json spec_con_voz.json voz.wav
# Lee la clave "voz" de cada escena (lo que dice el narrador), genera el audio con Piper
# (voz es_ES davefx, datos CC0) y alarga cada escena lo necesario para que quepa la frase.
# El modelo se descarga una vez a ~/.cache/bolsa_voz (o la carpeta de la variable VOZ_DIR).
import sys, json, os, glob, subprocess, wave, math
URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-es_ES-davefx-medium.tar.bz2"
DIR = os.environ.get("VOZ_DIR", os.path.expanduser("~/.cache/bolsa_voz")); FPS = 30; VELOCIDAD = 1.15

def modelo():
    f = glob.glob(os.path.join(DIR, "*.onnx"))
    if f and os.path.exists(f[0] + ".json"): return f[0]
    os.makedirs(DIR, exist_ok=True); tar = os.path.join(DIR, "m.tar.bz2")
    subprocess.run(["curl", "-fsSL", "--retry", "3", "-m", "240", "-o", tar, URL], check=True)
    subprocess.run(["tar", "xjf", tar, "-C", DIR, "--strip-components=1"], check=True); os.remove(tar)
    return glob.glob(os.path.join(DIR, "*.onnx"))[0]

def cargar():
    try: import piper_tts as p; p.PiperVoice
    except (ImportError, AttributeError):
        try: import piper as p; p.PiperVoice
        except (ImportError, AttributeError):
            subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--break-system-packages", "piper-tts==1.*"], check=True)
            import piper as p
    return p

p = cargar(); import numpy as np
v = p.PiperVoice.load(modelo()); cfg = p.SynthesisConfig(length_scale=1 / VELOCIDAD)
spec = json.load(open(sys.argv[1])); sr = v.config.sample_rate; partes = []
for e in spec["escenas"]:
    x = np.zeros(0)
    if e.get("voz"): x = np.concatenate([c.audio_float_array for c in v.synthesize(e["voz"], cfg)])
    n = math.ceil(max(e["dur"] if not len(x) else min(e["dur"], 3.5), len(x) / sr + 0.5) * FPS)
    if e["tipo"] == "leccion": n = max(n, int(5.0 * FPS))
    e["dur"] = n / FPS; y = np.zeros(round(n * sr / FPS)); i = int(0.15 * sr)
    y[i:i + len(x)] = x[:len(y) - i]; partes.append(y)
    print(f"{e['tipo']:8s} voz {len(x)/sr:4.1f}s  escena {e['dur']:4.1f}s")
print("TOTAL %.1f s" % sum(e["dur"] for e in spec["escenas"]))
w = wave.open(sys.argv[3], "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
w.writeframes((np.clip(np.concatenate(partes), -1, 1) * 32767).astype("<i2").tobytes()); w.close()
json.dump(spec, open(sys.argv[2], "w"), ensure_ascii=False)
