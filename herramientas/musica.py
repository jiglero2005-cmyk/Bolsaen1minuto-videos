# Uso: python3 musica.py salida.wav duracion [spec.json]
# Con spec.json añade efectos sincronizados: "whoosh" en cada cambio de escena y golpe cuando aterriza una cifra.
import numpy as np, wave, sys, json
sr=44100; dur=float(sys.argv[2]); bpm=100; beat=60/bpm
t=np.arange(int(sr*dur))/sr
def note(f): return 440*2**((f-69)/12)
# progresión Am - F - C - G (2 compases cada acorde)
prog=[[57,60,64],[53,57,60],[48,55,64],[55,59,62]]
bar=beat*4; out=np.zeros_like(t)
for i,ch in enumerate(prog*10):
    s=i*bar*2
    if s>=dur: break
    idx=(t>=s)&(t<s+bar*2); tt=t[idx]-s
    env=np.minimum(1,tt/0.8)*np.minimum(1,(bar*2-tt)/0.8)
    for m in ch:
        f=note(m)
        out[idx]+=env*(0.5*np.sin(2*np.pi*f*tt)+0.25*np.sin(2*np.pi*f*1.003*tt)+0.12*np.sin(2*np.pi*2*f*tt))*0.18
    # bajo
    f=note(ch[0]-12); out[idx]+=env*0.25*np.sin(2*np.pi*f*tt)
# bombo suave y hi-hat
for k in np.arange(0,dur,beat):
    n=int(k*sr); L=int(0.25*sr); tt=np.arange(L)/sr
    kick=np.sin(2*np.pi*(55+60*np.exp(-tt*30))*tt)*np.exp(-tt*12)*0.35
    if int(round(k/beat))%2==0: out[n:n+L]+=kick[:len(out[n:n+L])]
    h=int((k+beat/2)*sr); Lh=int(0.05*sr)
    if h+Lh<len(out): out[h:h+Lh]+=np.random.randn(Lh)*np.exp(-np.arange(Lh)/sr*80)*0.04
# fade in/out y suavizado
fade=np.minimum(1,np.minimum(t/0.4,(dur-t)/2.0)); out*=fade
out=np.convolve(out,np.ones(6)/6,mode="same")
out=out/np.max(np.abs(out))*0.6
# efectos sincronizados con las escenas
if len(sys.argv)>3:
    rng=np.random.default_rng(1); esc=json.load(open(sys.argv[3]))["escenas"]; ini=0.0
    def mete(sig,at,vol):
        n=int(at*sr)
        if n<0: sig=sig[-n:]; n=0
        m=min(len(sig),len(out)-n)
        if m>0: out[n:n+m]+=sig[:m]*vol
    L=int(0.32*sr); tt=np.arange(L)/sr
    nz=np.convolve(rng.standard_normal(L),np.ones(12)/12,mode="same")
    whoosh=nz*np.sin(np.pi*tt/tt[-1])**2
    Lh=int(0.45*sr); th=np.arange(Lh)/sr
    hit=np.sin(2*np.pi*(48+90*np.exp(-th*25))*th)*np.exp(-th*7)+rng.standard_normal(Lh)*np.exp(-th*60)*0.25
    for i,e in enumerate(esc):
        if i>0: mete(whoosh,ini-0.18,0.35)
        if e["tipo"]=="gancho": mete(hit,ini+1.0,0.55)
        if e["tipo"]=="cifra": mete(hit,ini+1.2,0.55)
        ini+=e["dur"]
    out=out/max(1,np.max(np.abs(out))/0.85)
w=wave.open(sys.argv[1],"wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((out*32767).astype(np.int16).tobytes()); w.close()
