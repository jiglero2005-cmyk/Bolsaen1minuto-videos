#!/usr/bin/env python3
# Plantilla "Bolsa en 1 Minuto" v2 (dinámica): python3 plantilla.py spec.json salida.mp4
# Fotograma suelto:  python3 plantilla.py --still spec.json <escena> <segundo> f.png
# Requiere: Pillow, ffmpeg, fuente Inter Display (/usr/share/fonts/opentype/inter/) o DejaVu como reserva.
#
# Novedades v2 (compatible con los spec de antes):
#  - El texto entra palabra a palabra con un pequeño "pop".
#  - *Palabras entre asteriscos* salen resaltadas con un marcador (verde por defecto;
#    en cada escena "acento": "rojo" | "verde" cambia el color).
#  - Las cifras (gancho, tabla, escena "cifra") cuentan desde 0 y "golpean" con zoom, temblor y brillo.
#  - Transiciones deslizadas entre escenas, zoom lento continuo y fondo con rejilla en movimiento.
#  - Escena nueva "cifra": un dato clave enorme a mitad de vídeo.
import sys, json, math, os, re, subprocess, tempfile
from concurrent.futures import ProcessPoolExecutor
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1080, 1920, 30
BG = (11, 15, 20); FG = (255, 255, 255); GREEN = (34, 197, 94); RED = (239, 68, 68)
GREY = (148, 163, 184); CARD = (22, 30, 42); TRACK = (30, 41, 59); GRID = (19, 25, 33)
FD = "/usr/share/fonts/opentype/inter/"
_fc = {}
def F(w, s):
    s = max(8, int(s)); k = (w, s)
    if k not in _fc:
        p = FD + f"InterDisplay-{w}.otf"
        if not os.path.exists(p):
            p = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if w in ("Bold", "Black", "SemiBold") else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
        _fc[k] = ImageFont.truetype(p, s)
    return _fc[k]
def col(c): return {"rojo": RED, "verde": GREEN, "gris": GREY, "blanco": FG}.get(c, FG)
def clamp(x): return max(0.0, min(1.0, x))
def ease(x): x = clamp(x); return 1 - (1 - x) ** 3
def back(x):  # easeOutBack: se pasa un poco y vuelve (efecto "pop")
    x = clamp(x); c = 1.7; return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2
_MD = ImageDraw.Draw(Image.new("RGB", (8, 8)))

# ---------- cifras que cuentan ----------
NUM = re.compile(r"\d[\d.]*(?:,\d+)?")
def contar(texto, p):
    """Devuelve el texto con su primer número al p (0-1) de su valor, con el mismo formato español."""
    m = NUM.search(texto)
    if not m or p >= 1: return texto
    raw = m.group(0); ent, _, dec = raw.partition(",")
    val = float(ent.replace(".", "") + ("." + dec if dec else "")) * p
    s = f"{val:,.{len(dec)}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if "." not in ent: s = s.replace(".", "")
    return texto[:m.start()] + s + texto[m.end():]

# ---------- texto palabra a palabra con resaltado ----------
def tokens(text):
    out, hl = [], False
    for w in text.split():
        start = w.startswith("*"); end = w.endswith("*") and (len(w) > 1 or not start)
        clean = w.strip("*")
        if start: hl = True
        out.append((clean, hl))
        if end: hl = False
    return [(w, h) for w, h in out if w]

def wrap(d, text, font, maxw):  # se mantiene por compatibilidad
    return [" ".join(w for w, _ in ln) for ln in wrap_tok(tokens(text), font, maxw)]

def wrap_tok(toks, font, maxw):
    lines, cur = [], []
    for tk in toks:
        t = " ".join(w for w, _ in cur + [tk])
        if not cur or _MD.textlength(t, font=font) <= maxw: cur.append(tk)
        else: lines.append(cur); cur = [tk]
    if cur: lines.append(cur)
    return lines

def block(im, d, t, t0, y, text, font, color, maxw=880, lh=1.12, acento=GREEN, stagger=0.05):
    lines = wrap_tok(tokens(text), font, maxw)
    step = int(font.size * lh); h = step * len(lines)
    if t < t0: return y + h
    asc = font.getmetrics()[0]; sp = _MD.textlength(" ", font=font)
    lay = Image.new("RGBA", (W, h + 120), (0, 0, 0, 0)); ld = ImageDraw.Draw(lay)
    words = []; k = 0
    for li, ln in enumerate(lines):
        ws = [_MD.textlength(w, font=font) for w, _ in ln]
        x = W / 2 - (sum(ws) + sp * (len(ws) - 1)) / 2
        for (w, hl), wd in zip(ln, ws):
            words.append((k, w, hl, x, wd, 60 + li * step)); x += wd + sp; k += 1
    # marcador detrás de las palabras resaltadas (crece de izquierda a derecha)
    for k, w, hl, x, wd, yy in words:
        if not hl: continue
        pm = ease((t - t0 - k * stagger - 0.25) / 0.35)
        if pm > 0:
            ld.rounded_rectangle([x - 10, yy + font.size * 0.12, x - 10 + (wd + 20) * pm, yy + font.size * 1.08],
                                 radius=int(font.size * 0.18), fill=acento + (70,))
    for k, w, hl, x, wd, yy in words:
        q = (t - t0 - k * stagger) / 0.32
        if q <= 0: continue
        a = int(255 * clamp(q * 1.6)); off = (1 - back(q)) * 34
        ld.text((x, yy + asc + off), w, font=font, fill=(acento if hl else color) + (a,), anchor="ls")
    im.alpha_composite(lay, (0, y - 60))
    return y + h

def glow_text(im, xy, text, font, color, a):
    """Brillo suave detrás de un texto (solo en su zona, para que sea rápido)."""
    bb = _MD.textbbox(xy, text, font=font, anchor="mm"); pad = 60
    box = (int(bb[0] - pad), int(bb[1] - pad), int(bb[2] + pad), int(bb[3] + pad))
    lay = Image.new("RGBA", (box[2] - box[0], box[3] - box[1]), (0, 0, 0, 0))
    ImageDraw.Draw(lay).text((xy[0] - box[0], xy[1] - box[1]), text, font=font, fill=color + (int(a),), anchor="mm")
    im.alpha_composite(lay.filter(ImageFilter.GaussianBlur(28)), (box[0], box[1]))

def cifra_golpe(im, d, t, s, y, size, t0=0.5, tc=0.6):
    """Cifra gigante que cuenta desde 0 y golpea al llegar. Devuelve el temblor de cámara."""
    if t < t0: return (0, 0)
    c = col(s.get("color", "rojo")); txt = contar(s["cifra"], ease((t - t0) / tc))
    size = min(size, size * 900 / max(1, _MD.textlength(s["cifra"], font=F("Black", size))))  # que nunca se salga
    tl = t - (t0 + tc)  # tiempo desde que la cifra "aterriza"
    punch = 1 + 0.22 * math.exp(-max(0, tl) * 9) if tl >= 0 else 0.8 + 0.2 * ease((t - t0) / tc)
    pulse = 1 + 0.025 * math.sin(t * 5)
    f = F("Black", size * punch * pulse)
    if tl >= 0: glow_text(im, (W // 2, y), txt, f, c, 150 * math.exp(-tl * 3) + 55)
    d.text((W // 2, y), txt, font=f, fill=c, anchor="mm")
    if 0 <= tl < 0.35:
        amp = 16 * (1 - tl / 0.35); return (amp * math.sin(tl * 90), amp * math.cos(tl * 70))
    return (0, 0)

# ---------- tipos de escena (todas las claves de texto en español; sin emojis: la fuente no los dibuja) ----------
def acento(s): return col(s.get("acento", "verde"))

def e_gancho(im, d, t, s):
    y = block(im, d, t, 0.0, 420, s["linea1"], F("Black", 120), FG, acento=acento(s), stagger=0.07)
    if s.get("linea2"): y = block(im, d, t, 0.2, y + 10, s["linea2"], F("Black", 120), FG, acento=acento(s), stagger=0.07)
    sh = cifra_golpe(im, d, t, s, 1030, 240, t0=0.45, tc=0.55)
    if s.get("sub"): block(im, d, t, 1.35, 1250, s["sub"], F("Bold", 64), GREY, acento=acento(s))
    return sh

def e_cifra(im, d, t, s):
    y = block(im, d, t, 0.0, 380, s.get("titulo", ""), F("Black", 92), GREEN, acento=acento(s))
    sh = cifra_golpe(im, d, t, s, max(y + 260, 860), s.get("tamano", 260), t0=0.4, tc=0.8)
    if s.get("sub"): block(im, d, t, 1.5, max(y + 260, 860) + 220, s["sub"], F("Bold", 64), GREY, acento=acento(s))
    return sh

def e_texto(im, d, t, s):
    a = acento(s)
    y = block(im, d, t, 0.0, 370, s["titulo"], F("Black", 92), GREEN, acento=a)
    if s.get("antes"): y = block(im, d, t, 0.4, y + 60, s["antes"], F("Bold", 64), GREY, acento=a); y -= 40
    y = block(im, d, t, 0.8 if s.get("antes") else 0.4, y + 60, s["cuerpo"], F("Black", 76), FG, acento=a)
    if s.get("despues"): block(im, d, t, s.get("t_despues", 2.2), y + 70, s["despues"], F("Bold", 58), GREY, maxw=860, acento=a)

def e_grafico(im, d, t, s):
    block(im, d, t, 0.0, 330, s["titulo"], F("Bold", 58), GREY, acento=acento(s))
    vals = s["valores"]; color = col(s.get("color", "rojo"))
    lo, hi = min(vals), max(vals); pad = (hi - lo) * 0.25 or 1; lo -= pad; hi += pad
    x0, x1, ytop, ybot = 160, 940, 520, 1300
    Y = lambda v: ybot - (v - lo) / (hi - lo) * (ybot - ytop)
    for i in range(5):
        v = lo + (hi - lo) * i / 4; pg = ease((t - i * 0.06) / 0.4)
        d.line([x0, Y(v), x0 + (x1 - x0) * pg, Y(v)], fill=TRACK, width=2)
        d.text((x0 - 18, Y(v)), s.get("formato", "{:.0f}").format(v), font=F("Medium", 30), fill=GREY + (int(255 * pg),), anchor="rm")
    n = len(vals); upto = 1 + ease((t - 0.4) / 1.8) * (n - 1)
    X = lambda i: x0 + i * (x1 - x0) / (n - 1)
    pts = [(X(i), Y(vals[i])) for i in range(n) if i <= upto]
    k = int(upto)
    if k < n - 1 and upto > k:
        fr = upto - k; pts.append((X(k) + (X(k+1) - X(k)) * fr, Y(vals[k]) + (Y(vals[k+1]) - Y(vals[k])) * fr))
    if len(pts) > 1:
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(lay).polygon(pts + [(pts[-1][0], ybot), (pts[0][0], ybot)], fill=color + (38,))
        im.alpha_composite(lay)
        d.line(pts, fill=color, width=12, joint="curve")
        ex, ey = pts[-1]; r = 16 + 14 * (0.5 + 0.5 * math.sin(t * 7))
        d.ellipse([ex - r - 8, ey - r - 8, ex + r + 8, ey + r + 8], outline=color + (110,), width=4)
        d.ellipse([ex-16, ey-16, ex+16, ey+16], fill=color)
        v = vals[0] + (vals[-1] - vals[0]) * ease((t - 0.9) / 1.3) if t > 0.9 else vals[0]
        lab = s.get("etiqueta", "{:.1f}").format(v).replace(".", ",")
        d.text((ex - 10, ey - 70) if vals[-1] <= vals[0] else (ex - 10, ey + 90), lab, font=F("Black", 64), fill=FG, anchor="rs")
    d.text((x0, 1340), s.get("inicio", ""), font=F("Medium", 32), fill=GREY, anchor="lt")
    d.text((x1, 1340), s.get("fin", ""), font=F("Medium", 32), fill=GREY, anchor="rt")

def e_lista(im, d, t, s):
    y = block(im, d, t, 0.0, 360, s["titulo"], F("Black", 92), GREEN, acento=acento(s)) + 60
    for i, tx in enumerate(s["items"][:3]):
        q = (t - (0.5 + i * 0.8)) / 0.4
        if q <= 0: y += 240; continue
        off = int((1 - back(q)) * 140) * (1 if i % 2 == 0 else -1)
        d.rounded_rectangle([90 - off, y, 990 - off, y + 210], radius=28, fill=CARD)
        rr = 50 * back(clamp((q - 0.3) * 1.5))
        d.ellipse([175 - off - rr, y + 105 - rr, 175 - off + rr, y + 105 + rr], fill=GREEN)
        if rr > 30: d.text((175 - off, y + 105), str(i + 1), font=F("Black", 54), fill=BG, anchor="mm")
        lines = wrap(d, tx, F("Bold", 50), 680)[:3]; yy = y + 105 - (len(lines) * 60) // 2
        for ln in lines: d.text((265 - off, yy), ln, font=F("Bold", 50), fill=FG, anchor="lt"); yy += 60
        y += 240

def e_tabla(im, d, t, s):
    y = block(im, d, t, 0.0, 380, s["titulo"], F("Black", 84), FG, acento=acento(s)) + 70
    for i, (nombre, valor, c) in enumerate(s["filas"][:4]):
        q = (t - (0.4 + i * 0.4)) / 0.4
        if q <= 0: y += 180; continue
        p = clamp(q); off = int((1 - back(q)) * 160) * (1 if i % 2 == 0 else -1)
        a = int(255 * p); lay = Image.new("RGBA", (W, 150), (0,0,0,0)); ld = ImageDraw.Draw(lay)
        ld.rounded_rectangle([90 + off, 0, 990 + off, 150], radius=24, fill=CARD + (a,))
        ld.rounded_rectangle([90 + off, 0, 102 + off, 150], radius=6, fill=col(c) + (a,))
        ld.text((140 + off, 75), nombre, font=F("Bold", 60), fill=FG + (a,), anchor="lm")
        ld.text((940 + off, 75), contar(valor, ease((t - 0.55 - i * 0.4) / 0.6)), font=F("Black", 68), fill=col(c) + (a,), anchor="rm")
        im.alpha_composite(lay, (0, y)); y += 180
    if s.get("nota"): block(im, d, t, 0.6 + 0.4 * len(s["filas"][:4]), y + 40, s["nota"], F("Bold", 50), GREY, maxw=860, acento=acento(s))

def e_leccion(im, d, t, s):
    a = acento(s)
    y = block(im, d, t, 0.0, 360, "LA LECCIÓN", F("Black", 92), GREEN, stagger=0.1)
    y = block(im, d, t, 0.45, y + 60, s["texto"], F("Black", 76), FG, acento=a, stagger=0.07)
    block(im, d, t, s.get("t_cta", 2.9), y + 90, "Sígueme para entender la bolsa en 1 minuto", F("Bold", 56), GREEN, maxw=860)
    d.text((W // 2, 1430), "Contenido informativo, no es asesoramiento financiero", font=F("Medium", 28), fill=GREY, anchor="mm")

TIPOS = {"gancho": e_gancho, "cifra": e_cifra, "texto": e_texto, "grafico": e_grafico, "lista": e_lista, "tabla": e_tabla, "leccion": e_leccion}

# ---------- composición del fotograma ----------
_glow = {}
def fondo(T, c):
    im = Image.new("RGBA", (W, H), BG + (255,)); d = ImageDraw.Draw(im)
    o = (T * 18) % 120  # rejilla que se desplaza despacio
    for x in range(-120, W + 120, 120): d.line([x + o, 0, x + o, H], fill=GRID, width=2)
    for y in range(-120, H + 120, 120): d.line([0, y + o, W, y + o], fill=GRID, width=2)
    if c not in _glow:  # mancha de luz suave del color de la escena
        g = Image.new("RGBA", (900, 900), (0, 0, 0, 0))
        ImageDraw.Draw(g).ellipse([150, 150, 750, 750], fill=c + (34,))
        _glow[c] = g.filter(ImageFilter.GaussianBlur(120))
    im.alpha_composite(_glow[c], (int(90 + 120 * math.sin(T * 0.35)), int(520 + 160 * math.cos(T * 0.27))))
    return im

def frame(spec, idx, t):
    escenas = spec["escenas"]; s = escenas[idx]; dur = s["dur"]
    start = sum(e["dur"] for e in escenas[:idx]); total = sum(e["dur"] for e in escenas)
    c = col(s.get("color", s.get("acento", "verde"))) if s["tipo"] in ("gancho", "cifra", "grafico") else GREEN
    im = fondo(start + t, c)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    sh = TIPOS[s["tipo"]](lay, d, t, s) or (0, 0)
    # transición: entra deslizando desde la derecha, sale hacia la izquierda; zoom lento continuo
    pin = 1.0 if idx == 0 else ease(t / 0.28); pout = ease((t - (dur - 0.22)) / 0.22) if idx < len(escenas) - 1 else 0
    dx = (1 - pin) * 220 - pout * 220 + sh[0]; dy = sh[1]
    z = 1 + 0.03 * (t / dur)
    if abs(z - 1) > 1e-3:
        lay = lay.resize((int(W * z), int(H * z)), Image.BILINEAR)
        lay = lay.crop(((lay.width - W) // 2, (lay.height - H) // 2, (lay.width - W) // 2 + W, (lay.height - H) // 2 + H))
    a = min(pin, 1 - pout)
    if a < 1: lay.putalpha(lay.getchannel("A").point(lambda v: int(v * a)))
    im.alpha_composite(lay, (int(dx), int(dy)))
    # cabecera y pie fijos
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 10], fill=TRACK); d.rectangle([0, 0, int(W * min(1, (start + t) / total)), 10], fill=GREEN)
    tag = s.get("etiqueta_superior", ""); f = F("Bold", 34)
    if tag:
        tw = d.textlength(tag, font=f); pp = back(t / 0.3) if idx else 1
        hw = (tw / 2 + 28) * pp
        if hw > 20:
            d.rounded_rectangle([W//2 - hw, 150, W//2 + hw, 214], radius=32, fill=TRACK)
            if pp > 0.8: d.text((W // 2, 182), tag, font=f, fill=GREY, anchor="mm")
    d.text((W // 2, 1500), spec.get("handle", "@bolsaen1minuto"), font=F("SemiBold", 36), fill=GREY, anchor="mm")
    return im.convert("RGB")

def render_escena(args):
    spec, idx, out = args
    n = int(round(spec["escenas"][idx]["dur"] * FPS)); tmp = out + ".part.mp4"
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", tmp], stdin=subprocess.PIPE)
    for i in range(n): p.stdin.write(frame(spec, idx, i / FPS).tobytes())
    p.stdin.close()
    if p.wait() != 0: raise RuntimeError("ffmpeg falló en escena %d" % idx)
    os.rename(tmp, out); return out

if __name__ == "__main__":
    if sys.argv[1] == "--still":  # --still spec.json idx t salida.png
        spec = json.load(open(sys.argv[2])); frame(spec, int(sys.argv[3]), float(sys.argv[4])).save(sys.argv[5]); sys.exit()
    spec = json.load(open(sys.argv[1])); out = sys.argv[2]
    tmpd = tempfile.mkdtemp()
    jobs = [(spec, i, os.path.join(tmpd, f"s{i}.mp4")) for i in range(len(spec["escenas"]))]
    with ProcessPoolExecutor() as ex: files = list(ex.map(render_escena, jobs))
    lst = os.path.join(tmpd, "l.txt"); open(lst, "w").write("".join(f"file '{f}'\n" for f in files))
    j = os.path.join(tmpd, "j.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", j], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", j, "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-shortest", "-movflags", "+faststart", out], check=True)
    print("OK", out)
