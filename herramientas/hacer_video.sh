#!/bin/bash
# Uso: bash hacer_video.sh spec.json salida.mp4   -> vídeo con música de fondo y, si las escenas traen "voz", narrador
# Si la voz falla, hace el vídeo solo con música y avisa con "AVISO: SIN VOZ".
set -e
D=$(cd "$(dirname "$0")" && pwd); T=$(mktemp -d); SPEC="$1"; VOZ=""
if grep -q '"voz"' "$1"; then
  if python3 "$D/voz.py" "$1" "$T/spec.json" "$T/voz.wav"; then SPEC="$T/spec.json"; VOZ=1; else echo "AVISO: SIN VOZ (falló el narrador)"; fi
fi
python3 "$D/plantilla.py" "$SPEC" "$T/mudo.mp4"
dur=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$T/mudo.mp4")
python3 "$D/musica.py" "$T/m.wav" "$dur" "$SPEC"
if [ -n "$VOZ" ]; then
  # la música baja sola cuando habla el narrador
  ffmpeg -y -loglevel error -i "$T/mudo.mp4" -i "$T/m.wav" -i "$T/voz.wav" -filter_complex "[2:a]loudnorm=I=-15:TP=-1.5,aresample=44100,pan=stereo|c0=c0|c1=c0,asplit[v][k];[1:a]volume=0.45,aresample=44100[m];[m][k]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=300[b];[b][v]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.9:level=0[a]" -map 0:v -map "[a]" -c:v copy -c:a aac -b:a 160k -shortest -movflags +faststart "$2"
else
  ffmpeg -y -loglevel error -i "$T/mudo.mp4" -i "$T/m.wav" -map 0:v -map 1:a -c:v copy -c:a aac -b:a 128k -af "volume=0.45" -shortest -movflags +faststart "$2"
fi
echo "OK $2"
