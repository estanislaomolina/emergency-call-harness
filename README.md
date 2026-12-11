# Emergency Call Harness

Simulador educativo de recepción de llamadas de emergencia. Permite entrevistar a un testigo ficticio, revisar la evidencia de cada dato, corregir una transcripción y practicar el despacho con una flota simulada. El operador conserva la decisión sobre qué datos confirmar y qué unidad asignar.

[Video de la demo](emergency/static/guide/recorrido.mp4)

<img src="emergency/static/guide/inicio.webp" alt="Pantalla de inicio de Emergency Call Harness con las opciones de simulación, audio, incidentes, despacho y laboratorio" width="720">

## Inicio rápido

Desde la raíz del repositorio, con Docker y Docker Compose instalados:

```sh
docker compose up --build -d
```

Abrí **Inicio → Simular una llamada** en el panel. Podés probar los 13 escenarios, revisar incidentes, usar la flota simulada y recorrer el laboratorio con **Reglas locales**. El proveedor de modelo se configura aparte. [Panel local](http://localhost:8501) · [API local](http://localhost:8000/docs)

Para detener los servicios, ejecutá `docker compose down`. Las sesiones persisten en el volumen `calls`.

### Sin Docker

Con Python 3.14, creá un entorno virtual e instalá las dependencias:

```sh
python -m venv .venv
```

Activá el entorno con `.venv\Scripts\Activate.ps1` en PowerShell o `source .venv/bin/activate` en Bash. Ejecutá `python -m pip install -r requirements-dev.txt`. Con el entorno activo en ambas terminales, ejecutá la primera línea en una y la segunda en la otra:

```sh
python -m uvicorn emergency.api:app --host 127.0.0.1 --port 8000
python -m streamlit run dashboard.py --server.address=127.0.0.1 --server.port=8501
```

## Demo de entrega

En **Cómo usar** está la guía ilustrada con preguntas para cada escenario y el video de 2 min 12 s. El video cubre llamada por texto, despacho, corrección de audio, micrófono, START, historial y laboratorio.

1. Iniciá **Dos ubicaciones en una llamada** y usá la pregunta sugerida. La carta distingue dónde está el testigo de dónde ocurrió el choque y muestra la cita correspondiente.
2. En **Despacho**, confirmá la dirección y pedí una propuesta al copiloto. La unidad pasa a **Asignada** cuando el operador aprueba el plan.
3. En **Cargar audio**, usá `demo_castellano.wav`, elegí **Castellano** y marcá los segmentos del testigo. Si Whisper escribe «Acasias», corregilo a «Acacias» y guardá el segmento.
4. Desde una simulación, abrí **Abrir llamada por voz** y elegí la entrada de audio. Podés usar la detección automática o **Grabar pregunta → Transcribir pregunta**.
5. En **Laboratorio**, reproducí un escenario para comparar aceptación directa, controles estructurales y verificación. En **Incidentes** podés consultar versiones anteriores.

### Audios incluidos

El paso 8 de **Cómo usar** ofrece cuatro diálogos sintéticos en castellano y, en un apartado separado, cinco MP3 escenificados con testigo en castellano y operador en francés. Los WAV cubren el choque del video, una corrección de altura, una corrección de cantidad de vehículos y un dato que el testigo desconoce. [Archivos, procedencia y licencia](emergency/static/guide/audio/README.md)

### Habilitar transcripción y micrófono

Con Docker, definí `ECH_STT_MODEL_FILE` con la ruta absoluta a un modelo multilingüe en formato GGML de whisper.cpp. Podés usar `ggml-base.bin` para reproducir la demo. Si usás `.env`, tomá `.env.example` como referencia. La variable opcional `ECH_STT_LIVE_MODEL_FILE` permite elegir un modelo distinto para voz en vivo.

```sh
docker compose -f compose.yaml -f compose.stt.yaml up --build -d
```

Sin Docker, definí `ECH_FFMPEG`, `ECH_WHISPER_CLI` y `ECH_WHISPER_MODEL` en la terminal de la API con las rutas a FFmpeg, whisper.cpp y el modelo. Reiniciá la API. Para voz en vivo podés indicar `ECH_WHISPER_MODEL_LIVE`. Permití el acceso al micrófono en el navegador. La reproducción del testigo usa una voz local en castellano cuando está disponible. [Modelos de whisper.cpp](https://huggingface.co/ggerganov/whisper.cpp) · [Piloto de transcripción](reports/stt-piloto.md)

## Qué controla el harness

El extractor propone campos con citas. El harness revisa permisos, versión y evidencia antes de escribir, y conserva las correcciones del operador. Si cambia un segmento de audio, reevalúa los datos que dependían de él. El copiloto usa herramientas tipadas y una flota ficticia. Georef consulta únicamente direcciones públicas de prueba. La recomendación START se recalcula si cambia el relato del testigo y el operador decide qué categoría registrar. El proyecto está destinado a simulaciones educativas.

El modo con modelo admite una API compatible con Chat Completions. Configurá `ECH_ALLOW_REMOTE=1`, `ECH_API_URL`, `ECH_MODEL` y `ECH_API_KEY` en el backend, y habilitá `ECH_ALLOW_REMOTE=1` en el panel. Usalo sólo con datos de prueba que puedas compartir con el proveedor. [Decisiones de arquitectura](docs/ADR.md)

## Verificación y documentación

Con las dependencias de desarrollo instaladas, las pruebas y las evaluaciones de reglas se ejecutan en local:

```sh
python -m pytest -q
python -m emergency.evaluate --output reports/local/offline.json
python -m emergency.cad_eval --output reports/local/cad.json
python -m emergency.skills_eval --output reports/local/skills.json
python -m emergency.triage_eval --output reports/local/triage.json
```

- [Propuesta del proyecto](docs/Propuesta%20-%20Emergency%20Call%20Harness.pdf) y [alcance funcional (PRD)](docs/PRD.md).
- [Resultados y corridas reproducibles](reports/README.md).
- [Fuentes y anotaciones de audio](docs/data-sources.md).
