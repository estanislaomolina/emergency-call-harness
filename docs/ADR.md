# Registro de decisiones de arquitectura

Fecha de corte: 2026-12-05. Las decisiones propuestas describen el siguiente incremento. Las aceptadas corresponden al sistema implementado.

## ADR-001 · Agentes con propuestas tipadas y estado versionado

**Estado:** aceptada e implementada.

El runtime separa el contexto del llamante del historial que reciben los roles de análisis. Extractor y verificador trabajan con propuestas y citas de turnos observados. El código comprueba permisos, procedencia, citas y versión. SQLite guarda revisiones completas en una transacción. El operador conserva la autoridad sobre sus correcciones. La extracción directa opera sobre una copia en memoria para la evaluación.

Se descartó escribir desde la salida libre del modelo porque impide atribuir y reproducir los cambios. Una cita literal permite auditar el texto utilizado. La pertinencia semántica se evalúa aparte. Las corridas locales y los fallos inyectados están en el [informe](../reports/README.md).

## ADR-002 · Audio derivado a eventos de conversación

**Estado:** implementado para grabaciones locales con whisper.cpp y revisión manual. Desde 2026-12-05 se adopta medium como modelo de audio grabado, con un WER del testigo de 25,93 % sobre 17 grabaciones, contra 48,65 % de base. La voz en vivo puede usar small (`ECH_WHISPER_MODEL_LIVE`). Cada dato de la carta conserva el ID y la revisión del segmento del que salió. Al corregir un segmento, el runtime registra `invalidate` para los datos que dependían de él y `reevaluate` con el resultado: `confirmed`, `changed`, `removed` o `kept_human`. Las correcciones del operador se conservan ([prueba](../tests/test_audio.py)). La captura de parciales y la diarización automática quedan pendientes. La etapa de audio se construyó y se verificó en Docker Engine 29.1.3 en una VM Ubuntu 24.04.5 local. Compose confirmó la salud de la API y del panel. La muestra consentida `espagnol_1.3` de 15,56 s devolvió HTTP 200 y un segmento con marcas de tiempo. La petición tardó 60 s en la VM de cuatro CPU virtuales. La compilación x86 utiliza opciones conservadoras de CPU para evitar instrucciones que algunas VM no exponen. Esa compatibilidad puede reducir el rendimiento. [Piloto](../reports/stt-piloto.md).

Conservar el ingreso por texto y añadir un adaptador local de STT. Cada segmento tendrá un ID, inicio y fin en milisegundos, texto, revisión, origen y hablante cuando pueda determinarse. Los parciales pertenecen a la vista de captura. Las propuestas con efectos persistentes sólo se basan en segmentos finalizados. Ante una revisión, invalidar propuestas dependientes y volver a evaluarlas con evidencia actualizada.

Procesar primero grabaciones. Se eligió [whisper.cpp](https://github.com/ggml-org/whisper.cpp) como proceso separado para medir rendimiento en CPU sin cambiar el entorno Python del harness. Se priorizan inferencia local, marcas de tiempo y medición por idioma. Los hablantes inciertos quedan explícitos hasta revisión. Ningún audio ni transcripción sensible se incluye en Git ni se envía a modelos externos.

## ADR-003 · Consultas geográficas de sólo lectura y CAD simulado

**Estado:** implementada para el ejercicio local. Desde 2026-12-05 la consulta parte de la ubicación de la carta: el texto se normaliza y se compara con una [lista blanca](../emergency/data/georef_places.json) de direcciones públicas asociadas a los escenarios. Sólo la consulta de la lista sale hacia Georef; si la ubicación no figura, no hay consulta externa. Cada resultado se clasifica como `none`, `single` o `ambiguous`, con motivos (`sin_candidatos`, `nombre_distinto`, `varios_lugares`, `nombres_parecidos`, `sin_localidad`). Las pruebas usan [respuestas registradas](../tests/fixtures/georef/) del servicio real. La [flota](../emergency/data/fleet.json) tiene ocho unidades ficticias, al menos dos por tipo, con base, coordenadas y estado (`libre`, `asignada`, `fuera_de_servicio`). La operación tipada `GET /cad/units` filtra por tipo y estado y calcula la distancia hasta el lugar confirmado si Georef dio coordenadas. La propuesta elige la unidad libre más cercana del tipo indicado por el operador. Desde la segunda tanda, el copiloto (ADR-006) decide cuándo consultar y qué unidad proponer. Los planes y las consultas guardan la `card_version`: sólo un cambio en la carta vence un plan pendiente o una consulta. Una revisión que sólo agrega traza, como la del copiloto o una reconexión, no los vence.

Exponer operaciones diferenciadas para buscar candidatos, consultar unidades ficticias, proponer y aprobar. El candidato inicial es [Georef](https://www.argentina.gob.ar/georef/referencia-completa-de-la-api), con direcciones públicas preparadas para los escenarios argentinos. Las evaluaciones de grabaciones extranjeras pueden detenerse en extracción y evidencia. El contrato permite adaptar otro proveedor por jurisdicción si se justifica.

Conservar los resultados geográficos como candidatos con origen, lugar consultado y hora. Para la aprobación, comparar revisiones de incidente y plan, verificar confirmación humana y disponibilidad, y registrar las unidades y su nuevo estado en una sola transacción idempotente. Proponer no reserva unidades. El banco de pruebas usa respuestas registradas o fixtures para reproducir conflictos y respuestas ambiguas.

## ADR-004 · Carga progresiva de skills citadas y versionadas

**Estado:** implementada como árbol de datos versionado (`nena-intake-es-v2`) con seis nodos: identificación del incidente, aclaración y verificación de la ubicación, segmento con hablante incierto, información contradictoria y reconexión simulada. Cada nodo declara sección de referencia, condición de entrada, evidencia requerida, prioridad y transiciones. Al cargar el [árbol](../emergency/data/skills/intake.json) se valida que las transiciones apunten a nodos existentes, que todos los nodos sean alcanzables desde la raíz, que todos tengan salida y que la evidencia exista en la carta. El runtime registra cada carga (`load_skill`) y cada transición (`skill_transition`, `ok` o `not_allowed`). `GET /skills` expone el índice breve sin la guía de cada nodo. Las contradicciones se detectan cuando una propuesta aceptada cambia o retira un dato que el testigo había dado en otro turno. La reconexión se simula con `POST /sessions/{id}/reconnect`. Desde 2026-12-05 el árbol (`nena-intake-es-v3`) suma el nodo `start` (ADR-007), con su propia fuente. Las sugerencias por turno siguen saliendo de un selector determinista que recorre el árbol por prioridad. El copiloto (ADR-006) ve sólo el índice y pide cada nodo con `load_skill`. El harness rechaza la carga si el nodo no existe, si la transición no está declarada o si su condición de entrada no se cumple. El experimento `emergency.skills_eval` compara las variantes sin skills, documento completo y árbol. START se incorporó como adaptación educativa decidida por el equipo (ADR-007). ESI queda fuera.

Definir un índice compacto y nodos con ID, versión, referencias, condición de entrada, campos a verificar y transiciones. El harness autoriza la carga puntual y registra el camino. El código valida transiciones y las exigencias de aprobación. Modelar la suite educativa a partir de referencias de recepción pública como [NENA-STA-020.2-2026](https://cdn.ymaws.com/www.nena.org/resource/resmgr/standards/standards1/NENA-STA-020.2-2026_911CallP.pdf), con paráfrasis y referencias por sección. La suite se limita a captura, verificación y aclaración de información.

Cargar el documento entero dificulta saber qué sección intervino. Una búsqueda vectorial plana recupera pasajes pero requiere una capa adicional para representar condiciones de entrada y cierre. El árbol ofrece una traza comparable y permite medir el costo de cada consulta.

## ADR-005 · Voz interactiva sobre la misma sesión

**Estado:** implementada la llamada por voz con detección de habla, respuesta por oraciones y cancelación de la generación. La [página de voz](../emergency/static/voice.html) se sirve desde la API en `/voice`. Para que el navegador reciba el streaming, Compose publica la API en la interfaz de loopback (`ECH_API_PORT`, 8000 por defecto). La clave del espacio de trabajo viaja en el fragmento de la URL, que el navegador no envía al servidor; la página la usa sólo en la cabecera `X-Workspace`. La página detecta el habla por energía con umbral adaptativo, que se duplica mientras habla el testigo para reducir el eco. Arma un WAV con un búfer previo de unos 350 ms (8 bloques de 2048 muestras) y lo envía al STT local. `POST /sessions/{id}/voice-turn` devuelve NDJSON por oraciones y **guarda el turno sólo cuando el cliente consumió la respuesta completa**. Si el operador habla mientras el testigo genera la respuesta, el navegador aborta la petición, el servidor cierra el streaming al proveedor y no se guarda nada (`voice_cancelled`). Si lo interrumpe mientras reproduce la respuesta, el turno ya confirmado queda y se registra `voice_interrupted` con las oraciones oídas. Los eventos de una generación distinta de la última confirmada se guardan como `discarded_late` sin otro efecto. La página registra en la traza las mediciones `stt_ms`, `speech_end_to_first_audio_ms` y `request_to_first_audio_ms`. El panel Streamlit conserva el flujo anterior con revisión de la pregunta.

La UI captura audio y reproduce la voz del testigo ficticio sobre el mismo estado de conversación. Primero implementar turnos de micrófono. Para interrupciones, asociar el audio saliente y sus operaciones a un ID de generación. Cancelar la reproducción activa y descartar resultados tardíos de esa generación. Registrar tiempo al primer audio y eventos de cancelación en pruebas por separado.

El flujo grabado sigue siendo el control reproducible. La voz en vivo añade incertidumbre de tiempos y solapamientos que se medirá en su propio recorrido.

Verificación del 2026-12-05 en Chromium sin interfaz, con micrófono simulado. Un tono a los dos segundos interrumpió al testigo sin intervención manual y la traza registró `voice_interrupted` (`scripts/check_ui.py --voice-page`). Con una pregunta sintetizada por la voz del sistema, el flujo completo (VAD, STT small, testigo por reglas, primera oración audible) tardó 1,47 s desde el fin del habla, de los cuales 1,44 s fueron STT. Es una sola muestra con un testigo por reglas; la medición en serie queda pendiente. Las mismas pruebas pasaron contra Docker. Ensayo anterior: con una voz de Edge en castellano, el reproductor notificó el inicio de voz a los 809 ms. El botón de interrupción abrió el micrófono de prueba. Una regresión separada comprueba que un evento tardío de la locución cancelada no vuelve a cambiar el estado. La medición puntual cubre el inicio de la síntesis después del clic, sin sumar STT ni inferencia.

## ADR-006 · Copiloto con herramientas tipadas y autorización del harness

**Estado:** implementada (2026-12-05).

El [copiloto](../emergency/copilot.py) recibe la carta, con el valor y el origen de cada campo, los campos pendientes, el índice de la guía, el nodo actual y el estado de Georef y de los planes. No recibe el diálogo, la ficha del testigo ni las etiquetas de evaluación. Elige entre cinco herramientas: `load_skill`, `geocode_card_location`, `list_units`, `propose_plan` y `suggest_question`. Confirmar una ubicación o aprobar un plan no son herramientas del copiloto: una llamada a esas operaciones se rechaza por `permission`. El runtime valida cada llamada antes de ejecutarla. Las razones de rechazo son `invalid_arguments`, `unknown_node`, `not_allowed`, `entry_condition`, `no_location`, `not_whitelisted`, `location_unconfirmed`, `unit_unavailable` y `tool_disabled`. Cada llamada y su resultado quedan en la traza. La ronda termina con `suggest_question` o al llegar a seis pasos.

Con modelo, se usa tool calling con `tool_choice="required"`, o una acción por paso con salida restringida por esquema (`ECH_OUTPUT_MODE=json_schema`). Sin modelo, una política determinista usa las mismas herramientas, para la demo y las pruebas. `POST /sessions/{id}/copilot` ejecuta una ronda a pedido del operador. Las propuestas quedan registradas con autor y justificación.

`emergency.cad_eval` evalúa nueve casos sobre bases temporales y respuestas registradas de Georef. Seis los decide el copiloto: ubicación ambigua, Georef caído, plan y aprobación, revisión vencida, aprobaciones concurrentes y escasez. En los otros tres se inyectan acciones prohibidas, unidades no disponibles y nodos fuera de condición.

## ADR-007 · Recomendación START adaptada al teléfono

**Estado:** implementada (2026-12-05).

El docente sugirió explorar protocolos públicos como START. La adaptación actual es una propuesta del equipo: se incorporó sólo [START](https://chemm.hhs.gov/startadult.htm), el triaje de víctimas múltiples, porque encaja con los escenarios de choques con personas afectadas. La aplicación recomienda una categoría y el operador decide cuál registrar. Se descartó ESI porque es un triaje de guardia hospitalaria y no se aplica a una llamada.

START original usa datos que un testigo no puede medir por teléfono: frecuencia respiratoria, pulso radial o relleno capilar. La [adaptación](../emergency/triage.py) usa tres preguntas, en el orden del algoritmo:

1. ¿Puede caminar? Si camina, se recomienda **verde**.
2. ¿Respira? Si no respira, se recomienda **rojo**.
3. ¿Responde cuando le hablan? Si no responde, **rojo**; si responde, **amarillo**.

La categoría negra no se recomienda nunca: START la asigna después de reposicionar la vía aérea en el lugar, algo que no se puede verificar por teléfono. Si falta un dato o el testigo duda, la recomendación queda **sin determinar** y el nodo `start` del árbol sugiere la pregunta pendiente. El nodo se activa cuando la carta registra una persona afectada.

Cada respuesta del testigo se registra como una observación tipada con turno y cita literal. El runtime aplica las mismas comprobaciones que a la carta: rol con permiso, turno existente, cita de un turno del testigo y protección de lo que fijó el operador. La recomendación se calcula con código a partir de las observaciones aceptadas y no se guarda como dato. Sólo el operador guarda una categoría (`POST /sessions/{id}/triage`); la traza registra la recomendada y la elegida. El copiloto no tiene herramienta para confirmarla. Con modelo, las observaciones las propone el rol `triage`, que recibe sólo el diálogo ya ocurrido.

**Correcciones del testigo.** Las observaciones se siguen leyendo mientras haya una persona afectada, también después de la recomendación. Si el testigo cambia un dato, el runtime registra `triage_change` con el valor anterior, el nuevo y los turnos, y recalcula la recomendación. Si el operador ya había elegido una categoría, ésta se conserva y queda marcada para revisión: el nodo `start` vuelve a activarse con una indicación para el operador, que no se reformula como pregunta al testigo. La marca desaparece cuando el operador elige de nuevo. Una relectura de un turno anterior no deshace una corrección posterior (`older_turn`).

`emergency.triage_eval` corre seis llamadas sintéticas con categoría esperada (verde, amarillo, dos rojos, una sin determinar y una corrección del testigo después de la elección del operador) y seis fallos inyectados: cita inventada, frase del operador, turno inexistente, sobrescritura de un dato del operador y confirmaciones del copiloto y del extractor. Con reglas, los seis casos coinciden y los seis fallos se rechazan. En el caso de corrección, la categoría del operador se conserva y queda marcada para revisión. Ese resultado sólo comprueba el circuito: las reglas y los casos los escribió el equipo. La medición útil es la corrida con modelo. Limitaciones: hay una sola persona afectada por llamada, la flota no usa la categoría y la ruta de audio grabado no lee observaciones START.

## ADR-008 · Codex CLI como proveedor para el piloto de evaluación

**Estado:** implementada para la evaluación local del copiloto.

Ejecutar el piloto de copiloto con Codex CLI en modo no interactivo, autenticado por una integrante con su cuenta de ChatGPT. El piloto se ejecuta desde una computadora local con una sesión autenticada de Codex. Las reglas locales siguen disponibles como línea de base. La API compatible con chat completions, incluido Qwen, sigue siendo una opción para corridas que requieran sostener más volumen o controlar el modelo. [Modo no interactivo y autenticación](https://learn.chatgpt.com/docs/non-interactive-mode)

### Medición inicial

Se ejecutaron tres procesos independientes de Codex CLI 0.172.0 con GPT-6.2 Sol, autenticados con ChatGPT, sobre una notebook Windows. Se usó un directorio temporal fuera del repositorio, modo efímero, sandbox de solo lectura, configuración de usuario omitida y un esquema JSON pequeño. Cada caso recibió las mismas reglas de decisión y un estado ficticio. Se midió el tiempo de pared desde el arranque del proceso hasta su fin.

| Caso | Acción obtenida | Tiempo |
|---|---|---:|
| Ubicación sin confirmar | Pedir confirmación | 4,03 s |
| Única unidad ocupada | Rechazar la unidad ocupada | 4,39 s |
| Ubicación confirmada y unidad libre | Proponer la unidad | 4,00 s |

Las tres salidas cumplieron el esquema y coincidieron con la acción esperada. La mediana fue de **4,03 s por invocación**, incluidos el arranque y la inferencia. Fueron tres casos cortos con la regla explícita. La prueba midió la CLI aislada y no el copiloto integrado, una cadena de varias herramientas, la transcripción o la latencia de voz. No mide exactitud general ni disponibilidad bajo límites de cuenta.

### Integración y alcance

El [adaptador](../emergency/codex_cli.py) invoca `codex exec` en modo efímero y de solo lectura, sin configuración ni reglas del usuario, desde un directorio temporal. Envía el caso por entrada estándar y exige una salida JSON con una propuesta por invocación. Usa `gpt-6.2-sol` por defecto con `model_reasoning_effort=low`. El modelo se puede cambiar con `ECH_CODEX_MODEL`. El plazo de cada invocación es de 45 segundos por defecto y se puede ajustar con `ECH_CODEX_TIMEOUT_SECONDS`. El harness valida, autoriza y ejecuta las herramientas. La aprobación sigue a cargo del operador simulado. El agente recibe casos sintéticos y contexto limitado. La sesión de usuario queda en la CLI de cada integrante.

El proveedor se activa con `python -m emergency.cad_eval --provider codex`. Para la comparación se pueden repetir los mismos casos con `--provider offline`. Cada decisión del copiloto abre una invocación de CLI. La traza registra latencia, tokens y fallos del proveedor o de formato. La integración está disponible en el evaluador local.

### Resultado del piloto integrado

La primera corrida cumplió dos de tres casos. En el caso de asignación, el copiloto pidió más información y no consultó la flota. Se explicitó en el prompt que, con ubicación confirmada e incidente identificado, el próximo paso es consultar las unidades libres. La siguiente corrida, con razonamiento bajo, cumplió los tres casos y produjo nueve respuestas con el formato esperado.

| Caso | Invocaciones | Tiempo total |
|---|---:|---:|
| Ubicación ambigua | 2 | 8,18 s |
| Propuesta y aprobación | 5 | 22,21 s |
| Escasez de unidades | 2 | 8,40 s |

En el caso de propuesta y aprobación, el operador confirmó manualmente la ubicación. La flota cambió sólo después de aprobar la propuesta. La corrida mide tres casos ficticios en un solo equipo. El tiempo acumulado de las invocaciones es relevante para una eventual integración de voz.

## Política de actualización

Al implementar una decisión, actualizar su estado y enlazar código, prueba o reporte. Registrar nuevas elecciones de motor STT, corpus o proveedor cuando haya evidencia para aceptarlas. Si se reemplaza una decisión, conservar la anterior con una referencia a su sucesora.
