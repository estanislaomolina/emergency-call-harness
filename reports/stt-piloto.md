# Piloto de transcripción local

Se midieron tres grabaciones escenificadas con testigo en castellano y operador en francés. Se usó [whisper.cpp b5907](https://github.com/ggml-org/whisper.cpp/releases/tag/b5907) con el [modelo Whisper base multilingüe](https://huggingface.co/ggerganov/whisper.cpp), detección automática de idioma y cuatro hilos de CPU. El SHA-256 del modelo utilizado es `60ed5bc3dd14eea856493d334349b405782ddcaf0028d4b5df4088345fba2efe`. Los audios se decodificaron a mono de 16 kHz antes de transcribir. [Fuente e identificación de los audios](../docs/data-sources.md)

| Caso | Segmentos | Tiempo local | WER |
|---|---:|---:|---:|
| espagnol_1.1 | 24 | 16,46 s | 87,36 % |
| espagnol_1.2 | 6 | 4,24 s | 89,66 % |
| espagnol_1.3 | 3 | 17,27 s | 86,05 % |

WER se calculó como distancia de edición por palabras sobre la referencia manual, sin etiquetas de hablante, ignorando mayúsculas y puntuación. El error agrupado fue de 241 sobre 275 palabras, o **87,64 %**. Esta medición cubre audio escenificado bilingüe y es insuficiente para estimar la calidad en llamadas espontáneas o monolingües. Las marcas temporales se usan para revisión, y la atribución del hablante se completa a mano. Los tiempos incluyen decodificación e inferencia local. [Resultados JSON](stt-piloto.json)

Al repetir la corrida con castellano como idioma de entrada, el error agrupado bajó de 241 a 196 ediciones sobre 275 palabras (**71,27 %**). El tercer caso siguió en 86,05 %. La configuración altera el resultado, pero el error sigue siendo alto con diálogos bilingües. [Segunda corrida JSON](stt-piloto-es.json)

La siguiente comparación debe medir errores en direcciones, números y hablantes, además de probar un modelo de mayor tamaño con llamadas monolingües y bilingües. Los audios y las transcripciones de las muestras quedan fuera del informe versionado.


## Ampliación a 17 grabaciones

Con el mismo motor y castellano como idioma de entrada, las 17 grabaciones escenificadas con testigo hispanohablante produjeron 913 ediciones sobre 1.251 palabras de referencia (**72,98 % de WER agrupado**). El error individual varió de 52,94 % a 96,62 % y el tiempo mediano fue de 4,77 segundos. Las referencias incluyen las intervenciones en francés del operador. La cifra combina ambos idiomas. [Resultados por grabación](stt-17-es.json)

```sh
python -m scripts.audio_pilot --all-spanish --language es --output reports/local/stt-17-es.json
```


## Comparación de modelos y error del testigo

El 2026-12-05 se repitió la corrida sobre las 17 grabaciones con [whisper.cpp b5907](https://github.com/ggml-org/whisper.cpp/releases/tag/b5907) compilado en un Apple M4, sólo CPU (`-ng`), cuatro hilos y castellano como idioma de entrada. Además del WER sobre la referencia completa, se informa el **WER del testigo**: la hipótesis completa se alinea con la referencia completa y cada edición se imputa al hablante de la palabra de referencia que toca. Una inserción se imputa al hablante de la palabra de referencia anterior. Con este criterio, el francés del operador deja de pesar sobre el error de lo que dice el testigo, que es la entrada de la Carta de Llamada.

| Modelo | SHA-256 (prefijo) | WER total | WER del testigo | Tiempo mediano |
|---|---|---:|---:|---:|
| base | `60ed5bc3` | 73,14 % (915/1.251) | 48,65 % (289/594) | 1,54 s |
| small | `1be3a9b2` | 63,95 % (800/1.251) | 37,37 % (222/594) | 2,82 s |
| medium | `6c14d5ad` | 60,91 % (762/1.251) | **25,93 %** (154/594) | 8,90 s |

La corrida base reproduce la cifra anterior (913 ediciones con otra compilación). Medium reduce a la mitad el error del testigo respecto de base y se adopta para el audio grabado. Por latencia, la voz en vivo puede usar small mediante `ECH_WHISPER_MODEL_LIVE`. Hay casos atípicos: con medium, `espagnol_1.5` queda en 85,71 % y `espagnol_2.10` en 69,23 %. Whisper con idioma fijo en castellano traduce parte de las intervenciones en francés del operador; eso explica la mayor parte del error total y no afecta al WER del testigo.

En Docker, sobre el mismo equipo (imagen arm64 con opciones de CPU conservadoras), la muestra `espagnol_1.3` de 15,5 s tardó 20,3 s con medium y 5,3 s con small, incluida la petición HTTP.

```sh
python -m scripts.audio_pilot --all-spanish --language es --model ggml-medium.bin \
  --segments-dir reports/local/segments-medium --output reports/local/stt-17-medium.json
```

Resultados por grabación: [base](stt-17-base.json), [small](stt-17-small.json), [medium](stt-17-medium.json). Los segmentos transcriptos quedan en `reports/local/`, fuera del control de versiones.
