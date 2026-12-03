# Evaluación reproducible

La corrida comparativa cubrió 13 conversaciones sintéticas y 205 comparaciones de campos por configuración. Se usó Qwen2.5-1.5B-Instruct Q4_K_M con llama.cpp b12939, temperatura 0 y salida restringida por esquema. La extracción por turno fue compartida. Los resultados son comparaciones literales sobre escenarios conocidos.

| Configuración | Aciertos | Valores incorrectos | Omisiones | Llamadas al modelo | Tokens | Tiempo acumulado |
|---|---:|---:|---:|---:|---:|---:|
| Directa | 103 | 89 | 13 | 41 | 14.323 | 584 s |
| Controles estructurales | 105 | 63 | 37 | 41 | 14.323 | 584 s |
| Controles y verificador | 105 | 60 | 40 | 103 | 27.053 | 767 s |

Los controles rechazaron 78 propuestas. Con el verificador se rechazaron 79. Una propuesta puede afectar varios turnos, por lo que los rechazos y los cambios de estado se cuentan por separado. El tiempo incluye una imputación de la extracción compartida a cada configuración. Las mediciones corresponden al laboratorio y excluyen llamante y asistente. Los cuatro roles se ejecutaron juntos en otra prueba interactiva por API con dos versiones de la llamada del kiosco.

La corrida con reglas locales obtuvo 192/205 coincidencias en las tres configuraciones. Los seis fallos inyectados comprobaron que el harness conservó intacta la carta. Las diferencias de redacción pueden contar como errores en esta métrica. No se evaluó el uso en emergencias reales.

- [Corrida comparativa con modelo local](modelo-local.json)
- [Corrida con reglas locales](offline.json)


## Reproducir la corrida de modelo

Obtener [llama.cpp b12939](https://github.com/ggml-org/llama.cpp/releases/tag/b12939) y el archivo `qwen2.5-1.5b-instruct-q4_k_m.gguf` del [repositorio oficial del modelo](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF). El SHA-256 del GGUF utilizado fue `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e`.

Iniciar el servidor de inferencia con cuatro hilos de CPU:

```sh
llama-server -m qwen2.5-1.5b-instruct-q4_k_m.gguf -t 4 -c 4096 -np 1 --host 127.0.0.1 --port 8763 --jinja --alias ech-local
```

Desde PowerShell, con el entorno Python del proyecto activo:

```powershell
$env:ECH_API_URL='http://127.0.0.1:8763/v1/chat/completions'
$env:ECH_MODEL='ech-local'
$env:ECH_API_KEY='local-demo'
$env:ECH_OUTPUT_MODE='json_schema'
$env:ECH_TIMEOUT_SECONDS='90'
$env:ECH_INPUT_USD_PER_M='0'
$env:ECH_OUTPUT_USD_PER_M='0'
python -m emergency.suite --output reports/local/modelo-serie.json
```

El valor de la clave en este ejemplo es un marcador para el servidor local. El importe cero corresponde a tarifas de API configuradas en cero. El cálculo no incluye hardware ni electricidad.
