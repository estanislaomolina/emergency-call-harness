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
