#!/bin/sh
# Run every model-based evaluation of the second batch. Needs the model server (docs/lab-gpu.md)
# and, for the audio experiment, local STT segments (python -m scripts.audio_pilot ... --segments-dir).
# Each step writes to reports/local/<ECH_MODEL>/ and the long ones resume if interrupted.
set -eu
: "${ECH_API_URL:?Configurá el servidor del modelo (docs/lab-gpu.md)}"
: "${ECH_MODEL:?}"
OUT="reports/local/${ECH_MODEL}"
SEGMENTS="${ECH_SEGMENTS_DIR:-reports/local/segments-medium}"
mkdir -p "$OUT"
export ECH_ALLOW_REMOTE=1

echo "1/6 Comprobación del servidor"
python -m scripts.check_model

echo "2/6 Configuraciones del harness sobre los 13 diálogos sintéticos"
python -m emergency.suite --output "$OUT/suite.json"

echo "3/6 Casos de despacho con el copiloto"
python -m emergency.cad_eval --provider remote --output "$OUT/cad.json"

echo "4/6 Experimento de skills (13 escenarios x 3 variantes)"
python -m emergency.skills_eval --provider remote --output "$OUT/skills.json"

echo "5/6 Recomendación START (5 llamadas)"
python -m emergency.triage_eval --provider remote --output "$OUT/triage.json"

echo "6/6 Audio: transcripción automática y humana"
if [ -d "$SEGMENTS" ]; then
  python -m emergency.audio_eval --provider remote --segments-dir "$SEGMENTS" --output "$OUT/audio.json"
else
  echo "Sin segmentos en $SEGMENTS: correr antes scripts.audio_pilot con --segments-dir."
fi
echo "Resultados en $OUT"
