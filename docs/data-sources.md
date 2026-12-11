# Fuentes candidatas para el corpus de audio

Revisión documental: 2026-12-04. La ficha de origen acompaña a cada muestra. El repo conserva referencias, anotaciones permitidas y resultados reproducibles. La entrega incluye cinco MP3 escenificados del corpus y cuatro WAV sintéticos en castellano. [Archivos distribuidos y licencia](../emergency/static/guide/audio/README.md)

| Fuente | Qué podemos afirmar | Uso previsto |
|---|---|---|
| [Multilingual Emergency Calls](https://huggingface.co/datasets/SoumiaDermouche/multilingual-emergency-calls) | 77 llamadas escenificadas con consentimiento de distribución y ficha Etalab 2.0. Incluye MP3, transcripción manual y traducción. Hay 17 llamadas con testigo en castellano. El operador habla francés. El catálogo muestra duraciones de 14,6 a 72,4 segundos. | Candidato principal para el piloto de STT. Evaluar el idioma original de cada hablante y atribuir la fuente. |
| [ASAPS · NIST](https://asapsdata.nist.gov/) | Incidentes escenificados con grabaciones y flujos relacionados. NIST documenta consentimiento para investigación y un proceso de acceso con token temporal. | **Descartado (2026-12-05).** Era opcional y el registro de NIST no funciona. La página no menciona llamadas al 911 ni registros CAD. |
| [911 Recordings · Kaggle](https://www.kaggle.com/datasets/louisteitelbaum/911-recordings) y [911 Project](https://github.com/n8maxey/911project) | Candidatos para grabaciones de llamadas espontáneas. El repositorio documenta audios truncados y material censurado. La revisión pública no permitió verificar una licencia aplicable a cada grabación. Falta confirmar origen, permisos y solapamiento antes de incorporar ese material. | Inspeccionar una muestra sólo cuando esté confirmada la autorización de uso prevista. Deduplicar por origen y hash. Evitar pasajes identificables en entregables. |
| [NENA · estándares](https://www.nena.org/page/standards) | Referencias públicas para el procesamiento de llamadas. | Fuente de las skills, con versión y sección. No es un corpus de audio. |

Para admitir un clip, registrar ID, enlace y revisión de origen, tipo de grabación, condiciones de uso y atribución, idioma por hablante, duración medida, hash y etiqueta de calidad. El piloto comprobará apertura del archivo, legibilidad del audio y correspondencia con la transcripción de referencia. Las duraciones del catálogo corresponden a metadatos publicados.

## Prueba de acceso y decodificación

El 2026-12-04 descargamos en memoria tres MP3 consentidos de Multilingual Emergency Calls. FFmpeg decodificó los tres a PCM mono de 16 kHz con señal no vacía. Se verificó que cada registro incluye una transcripción manual. La prueba inicial comprobó la decodificación. El [piloto de STT](../reports/stt-piloto.md) posterior midió la diferencia con la referencia manual en las 17 grabaciones con testigo hispanohablante.

| ID | Duración medida | SHA-256 |
|---|---:|---|
| espagnol_1.1 | 54,37 s | `1f75207448de4b7632a0973fc895b5bbb367c5526f21f32cae8f72f71b26be94` |
| espagnol_1.2 | 20,31 s | `8f8d39a01954a836e59096211ee90f1868e8074e51a3940084546e0bc85037f6` |
| espagnol_1.3 | 15,56 s | `49578725dddb9d73ff5193224ae52cc01d8fc0b4090d43784c3fa3321e1c4eb4` |

## Verificación de permisos de llamadas espontáneas

La [API pública de Kaggle](https://www.kaggle.com/api/v1/datasets/view/louisteitelbaum/911-recordings) devuelve `licenseName: Unknown` para 911 Recordings. La [API de GitHub](https://api.github.com/repos/n8maxey/911project) devuelve `license: null` para el repositorio espejo. Estas consultas no establecen condiciones documentadas de uso para los audios originales. No se incorporaron audios de esas colecciones. El piloto conserva la fuente escenificada consentida y sus métricas.

**Actualización 2026-12-05.** Antes de usar 911 Recordings hay que confirmar sus condiciones de uso: la licencia publicada sigue figurando como desconocida. Si se confirman, las grabaciones se usarán sólo en las computadoras del equipo, sin versionar audios, transcripciones ni pasajes identificables, y el informe atribuirá la fuente. Están en inglés, así que la evaluación llegaría hasta transcripción y extracción, sin Georef.

## Anotación de las 17 grabaciones

Revisión: 2026-12-05. **Estado: borrador pendiente de revisión humana.** El archivo [audio_annotations.json](../emergency/data/audio_annotations.json) cubre las 17 grabaciones escenificadas con testigo hispanohablante: 137 intervenciones, 64 de ellas del testigo. Cada registro incluye ID, SHA-256, duración medida con FFprobe, idioma por hablante, licencia y atribución de la fuente. El esquema y su validación están en [annotations.py](../emergency/annotations.py).

- **Turnos.** Número y hablante de cada intervención, según la transcripción manual del dataset. El repositorio no copia el texto de las transcripciones.
- **Estado esperado.** Después de cada intervención del testigo se anotan los cambios en los cinco campos de la carta. Cada valor lleva `key_terms`: los términos que tienen que aparecer para considerar correcto un dato crítico, como calle, altura o localidad. Esto permite medir errores de dirección sin depender de la redacción.
- **Indicadores por turno.** Incertidumbre (5), confirmación con un «sí» de un dato propuesto por el operador (4), respuesta que sólo se entiende con la pregunta (3), dos ubicaciones en una frase (1), lugar que no es del incidente (1) y respuesta no pertinente (1).
- **Calidad.** Trece llamadas quedan localizables con la información dada y una es una consulta no urgente. Ruido, solapamiento, cortes y fragmentos ininteligibles quedan en `null` hasta una escucha humana.
- **Tiempos.** Son aproximados: cada turno toma el rango de los segmentos de whisper.cpp medium que contienen palabras alineadas con su referencia. 61 de las 64 intervenciones del testigo obtuvieron un rango. La mayoría de las intervenciones del operador quedan sin rango, porque el STT con idioma castellano tradujo el francés. Los rangos no se verificaron escuchando el audio.

Los estados esperados y los indicadores son una primera versión preparada a partir de la transcripción de referencia. Antes de usarlos para informar resultados, el equipo debe escuchar cada grabación, confirmar o corregir los valores, completar los campos de calidad y cambiar `review_status` a `revisado`. Para recalcular tiempos y duraciones sin tocar las anotaciones, usar `python -m scripts.annotation_timing --segments-dir reports/local/segments-medium`.
