# Modelo en la GPU del laboratorio

El harness se conecta a cualquier servidor compatible con la API de chat completions. Para las corridas finales se usa **Qwen2.5-14B-Instruct** servido en la GPU del laboratorio. El servidor sólo tiene que estar encendido mientras se ejecutan evaluaciones con modelo, se mide la voz en vivo o se hace la demo con modelo. El desarrollo y las pruebas usan el modo offline.

## 1. Elegir el modelo según la memoria de la GPU

| Memoria de la GPU | Modelo | Nota |
|---|---|---|
| 16 GB o más | `Qwen/Qwen2.5-14B-Instruct-AWQ` | Opción recomendada. |
| 12 GB | `Qwen/Qwen2.5-7B-Instruct-AWQ` | Si el 14B no entra. |
| 24 GB o más | `Qwen/Qwen2.5-7B-Instruct` | 7B sin cuantizar. |

Consultar la memoria con `nvidia-smi`. Registrar en el informe qué modelo se usó.

## 2. Levantar el servidor en la máquina del laboratorio

Con vLLM, en un entorno Python del laboratorio:

```sh
python -m venv ~/ech-vllm && . ~/ech-vllm/bin/activate
pip install "vllm>=0.8.3"   # tool_choice="required" para el copiloto
export ECH_LAB_KEY=$(python -c "import secrets; print(secrets.token_urlsafe(24))")
echo "$ECH_LAB_KEY"   # copiar: se usa del lado del harness
vllm serve Qwen/Qwen2.5-14B-Instruct-AWQ \
  --served-model-name ech-lab --host 127.0.0.1 --port 8763 \
  --max-model-len 8192 --gpu-memory-utilization 0.85 \
  --enable-auto-tool-choice --tool-call-parser hermes \
  --api-key "$ECH_LAB_KEY"
```

Alternativa con llama.cpp, si vLLM no está disponible:

```sh
llama-server -hf Qwen/Qwen2.5-14B-Instruct-GGUF:Q4_K_M --jinja -ngl 99 -c 8192 \
  --host 127.0.0.1 --port 8763 --alias ech-lab --api-key "$ECH_LAB_KEY"
```

El servidor escucha sólo en `127.0.0.1` de la máquina del laboratorio. No exponerlo en la red.

## 3. Conectar el harness

Desde la computadora donde corre el harness, abrir un túnel SSH y dejarlo abierto mientras se usa el modelo:

```sh
ssh -N -L 8763:127.0.0.1:8763 usuario@maquina-del-laboratorio
```

En otra terminal, con el entorno del proyecto:

```sh
export ECH_ALLOW_REMOTE=1
export ECH_API_URL=http://127.0.0.1:8763/v1/chat/completions
export ECH_MODEL=ech-lab
export ECH_API_KEY=<valor de ECH_LAB_KEY>
export ECH_OUTPUT_MODE=tools
export ECH_TIMEOUT_SECONDS=120
python -m scripts.check_model
```

`check_model` hace una llamada por rol y una ronda del copiloto con herramientas, e informa si el servidor respeta los esquemas. Con Docker, poner los mismos valores en `.env` usando `http://host.docker.internal:8763/v1/chat/completions` como URL.

Si el túnel no es posible, clonar el repositorio en la máquina del laboratorio y correr ahí las evaluaciones con la URL local. Las evaluaciones escriben sus resultados en `reports/local/` y se pueden retomar si se cortan.

## 4. Corridas de la segunda tanda

Con el túnel abierto y las variables del paso 3:

```sh
./scripts/lab_runs.sh
```

El script ejecuta, en orden: la comprobación del servidor, las tres configuraciones del harness sobre los 13 diálogos, los casos de despacho con el copiloto, el experimento de skills y el experimento de audio. Los resultados quedan en `reports/local/<ECH_MODEL>/`. Si se corta, volver a ejecutarlo: la suite y el experimento de skills retoman donde quedaron.

El experimento de audio necesita los segmentos del STT en la computadora que corre el harness (`reports/local/segments-medium/`). Para generarlos: `python -m scripts.audio_pilot --all-spanish --language es --model ggml-medium.bin --segments-dir reports/local/segments-medium --output reports/local/stt-medium.json`. Sus resultados son provisionales mientras las anotaciones sigan en borrador.

Para la latencia de voz, levantar la API con el modelo configurado y el STT local, y ejecutar `python -m scripts.voice_latency --api http://localhost:8000 --provider remote --turns 20 --output reports/local/<modelo>/voice.json`. Para incluir el inicio real de la voz sintetizada, hacer además una llamada a mano en un navegador normal y resumirla con `--workspace` y `--session`.
