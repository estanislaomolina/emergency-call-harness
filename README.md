# Emergency Call Harness

Aplicación educativa para entrevistar a un testigo ficticio y observar cómo cambia una Carta de Llamada. El operador puede hacer preguntas, inspeccionar las citas del extractor, corregir un campo y consultar versiones anteriores. El laboratorio compara tres configuraciones sobre transcripciones idénticas. Todos los casos distribuidos son sintéticos. El sistema no está destinado a la atención real de emergencias.

## Documentación del proyecto

- [PRD y alcance tras la devolución docente](docs/PRD.md)
- [Decisiones de arquitectura](docs/ADR.md)
- [Fuentes de audio y estado de verificación](docs/data-sources.md)
- [Modelo en la GPU del laboratorio](docs/lab-gpu.md)
- [Guion de la demo](docs/demo.md)
- [Informe de resultados](docs/informe.md)

## Ejecutar con Docker

Desde la carpeta del repositorio:

```sh
docker compose up --build -d
```

Abrir [el panel](http://localhost:8501). Una build limpia (`docker compose build --no-cache`) se verificó el 2026-12-05 en Docker Desktop 29.2.1 (arm64): la imagen incluye la página de voz y los datos de skills, flota, Georef y START, y desde la API respondieron la página de voz, la consulta a Georef desde la carta, la confirmación de la ubicación, el despacho con aprobación y START con corrección. Esa verificación no incluyó STT ni micrófono. Compose ejecuta una API FastAPI y una interfaz Streamlit sobre la misma imagen. Ambas se publican sólo en la interfaz de loopback: el panel en el 8501 y la API en el 8000, que usa la página de voz. Si el puerto 8000 está ocupado, definir `ECH_API_PORT` y `ECH_PUBLIC_API`, por ejemplo `ECH_API_PORT=8010 ECH_PUBLIC_API=http://localhost:8010`. SQLite persiste en el volumen `calls`. El modo inicial usa reglas locales y funciona sin clave de API. Para detener el despliegue, ejecutar `docker compose down`.

## Ejecutar sin Docker

Con Python 3.14, crear un entorno virtual, activarlo e instalar `python -m pip install -r requirements-dev.txt`. Abrir dos terminales en la raíz con el entorno activo:

```sh
python -m uvicorn emergency.api:app --host 127.0.0.1 --port 8000
python -m streamlit run dashboard.py --server.address=127.0.0.1 --server.port=8501
```

El panel usa `ECH_BACKEND` para localizar la API. Su valor predeterminado es `http://127.0.0.1:8000`. La API ofrece documentación interactiva en `/docs` y usa `ECH_DB` o `var/calls.sqlite3` como base de datos.

## Recorrido para la demo

La pestaña **Cómo usar** incluye una demo ilustrada de la llamada, despacho, audio, voz, START, incidentes y laboratorio. También reúne preguntas de prueba para los 13 escenarios. En una copia local con `var/demo/recorrido.mp4`, la pestaña muestra la grabación de pantalla.

1. Desde **Inicio**, pulsar **Simular una llamada**, elegir **Dos ubicaciones en una llamada** y pulsar **Iniciar simulación**. Los controles y el proveedor se eligen en **Configuración avanzada**. La primera intervención ubica al testigo en el kiosco. La ubicación del choque está pendiente.
2. En **Tu próxima pregunta**, pulsar **Usar pregunta sugerida** o escribir **¿Dónde ocurrió el incidente?**. Revisar el texto y pulsar **Preguntar**. Abrir la carta y ver el valor propuesto y la cita del turno 3.
3. En **Confirmar o corregir un dato**, guardar la ubicación con un valor elegido por el operador. Repetir la pregunta. En la traza aparece el rechazo `human_review` y la corrección humana se conserva.
4. Abrir **Incidentes**, seleccionar la llamada y recorrer las revisiones. En **Acceso a mi registro** se puede guardar la clave o recuperar un registro anterior.
5. En **Laboratorio**, reproducir **Ubicaciones en una misma frase**. Comparar el estado esperado y el obtenido. Revisar también los fallos deliberados. Las divergencias son parte del experimento.

## Audio grabado

Configurar en el backend `ECH_FFMPEG`, `ECH_WHISPER_CLI` y `ECH_WHISPER_MODEL` con rutas a los ejecutables de FFmpeg y [whisper.cpp](https://github.com/ggml-org/whisper.cpp), y a un modelo multilingüe. Se recomienda `ggml-medium.bin` para grabaciones. La variable opcional `ECH_WHISPER_MODEL_LIVE` define un modelo más rápido, por ejemplo `ggml-small.bin`, para la voz en vivo. Reiniciar el backend y pulsar **Cargar audio** en **Inicio**. La integración se verificó en ejecución local. Para incluir las herramientas en Docker, definir `ECH_STT_MODEL_FILE` con la ruta absoluta al GGML elegido en el [piloto](reports/stt-piloto.md) y, opcionalmente, `ECH_STT_LIVE_MODEL_FILE`. Después, ejecutar `docker compose -f compose.yaml -f compose.stt.yaml up --build -d`. Compose monta los modelos como sólo lectura. La variante con audio se construyó y verificó en Docker Engine 29.1.3 sobre una VM Linux local con cuatro CPU virtuales. El chequeo del panel respondió y la API transcribió una muestra de 15,56 segundos. En ese entorno la petición tardó 60 segundos. [Verificación y límites](docs/ADR.md#adr-002--audio-derivado-a-eventos-de-conversación). La imagen predeterminada de texto conserva su arranque liviano.

Importar una grabación de hasta 8 MiB y 120 segundos. El transcriptor local produce segmentos con marcas de tiempo. El operador escucha desde el segmento seleccionado, identifica al hablante y puede corregir el texto. La Carta de Llamada se recompone con el extractor por reglas a partir de los segmentos identificados como testigo. Cada dato muestra el segmento y la revisión de la que salió. Al corregir un segmento, los datos que dependían de él se invalidan y se reevalúan, y la traza registra el resultado. Las correcciones humanas de la carta se conservan. El historial guarda las versiones de transcripción y la carta en SQLite. La grabación queda disponible para reproducción en la sesión activa del navegador.

El audio temporal se procesa en el equipo. Para repetir la medición de los tres casos consentidos, ejecutar `python -m scripts.audio_pilot --output reports/local/stt-piloto.json`. Con `--all-spanish --language es --model <ggml>` se miden las 17 grabaciones y se informa también el WER del testigo. El [informe de STT](reports/stt-piloto.md) compara base, small y medium. Las [anotaciones de las 17 grabaciones](docs/data-sources.md#anotación-de-las-17-grabaciones) son un borrador pendiente de revisión humana.

## Despacho simulado, skills y micrófono

En **Despacho simulado**, elegir un incidente y buscar en Georef la **ubicación de la carta**, o una dirección pública de prueba. La ubicación se compara con una lista blanca de direcciones asociadas a los escenarios; sólo esa consulta sale hacia Georef, nunca el texto de la llamada. El panel indica si el resultado es único, ambiguo o vacío, y por qué. Si la dirección de la carta es correcta, pulsar **Confirmar esta dirección**. Georef es una alternativa para revisar una dirección dudosa. Si falta la ubicación o requiere cambios, usar **Editar la dirección o revisar la carta**.

La flota ficticia tiene ocho unidades con base, estado y distancia al lugar confirmado. La consulta tipada `GET /cad/units?kind=&status=&sid=` filtra por tipo y estado. La propuesta elige la unidad libre más cercana del tipo seleccionado por el operador. Sólo la aprobación manual ocupa la unidad. Dos incidentes del mismo registro comparten flota. Un cambio en la carta invalida un plan pendiente y una aprobación repetida conserva el resultado. Rechazar un plan pendiente deja la flota disponible y liberar una asignación activa devuelve el recurso al ejercicio.

Las sugerencias de recepción salen de un [árbol de skills](emergency/data/skills/intake.json) con siete nodos: identificación del incidente, aclaración y verificación de la ubicación, revisión de audio con hablante incierto, información contradictoria, reconexión y recomendación START. Cada nodo declara su sección de referencia, condición de entrada, evidencia requerida y transiciones. El árbol se valida al cargarse. El panel muestra el nodo activo y el recorrido, y la traza registra cada carga y transición. **Simular corte y reconexión** activa el nodo de reconexión. El asistente con modelo sólo recibe el paso aplicable. [Decisiones de arquitectura](docs/ADR.md)

**Abrir llamada por voz** abre una página servida por la API para hablar con el testigo sin botones. La detección de habla del navegador envía cada pregunta al STT local. Podés elegir la entrada de audio o usar **Grabar pregunta** y **Transcribir pregunta**. El testigo responde por oraciones con la voz local del navegador. Si el operador habla mientras el testigo responde, se corta la voz; si la respuesta todavía se estaba generando, también se cancela la generación y el turno no se guarda. La traza registra interrupciones y tiempos. Para verificarla con un micrófono simulado: `python -m scripts.check_ui --voice-page http://localhost:8000 --skip-panel` (agregar `--channel chromium` si no hay Edge).

En la conversación, la entrada **Micrófono** permite grabar, transcribir localmente y revisar la pregunta antes de enviarla al testigo. El botón **Escuchar testigo** usa una voz en castellano instalada en el navegador o sistema y habilita **Interrumpir** durante la reproducción. Si no hay una voz local disponible, la respuesta queda visible como texto. **Interrumpir y grabar** detiene la lectura activa y abre el micrófono en una sola acción. Los eventos tardíos del lector se descartan. El flujo conserva la revisión de la transcripción y trabaja por turnos; no cancela la inferencia del modelo. Con Playwright y el STT habilitado, verificar el flujo de navegador con `python -m scripts.check_ui --voice --url http://localhost:8872`.

## Copiloto

En **Despacho**, **Buscar en el mapa con el copiloto** verifica una dirección pendiente. Con la dirección confirmada, **Proponer unidad con el copiloto** usa la flota para preparar un plan. El copiloto decide qué herramientas usar: cargar un nodo de la guía, buscar en Georef la ubicación de la carta, consultar la flota ficticia y proponer una unidad. Siempre termina con una pregunta sugerida. No puede confirmar ubicaciones ni aprobar planes. El panel muestra cada herramienta usada y si el harness la bloqueó. Los planes indican quién los propuso y con qué justificación. Sin modelo, el copiloto sigue una política determinista con las mismas herramientas. [Decisión de arquitectura](docs/ADR.md#adr-006--copiloto-con-herramientas-tipadas-y-autorización-del-harness)

## Recomendación START

Cuando la carta registra una persona afectada, el nodo **Recomendación START** del árbol sugiere tres preguntas en orden: si la persona camina, si respira y si responde cuando le hablan. Cada respuesta queda con su turno y su cita. El panel muestra la categoría recomendada (verde, amarillo o rojo) o **sin determinar** si falta un dato. El operador elige la categoría y la traza guarda la recomendada y la elegida. Si el testigo corrige un dato, la recomendación se recalcula; si el operador ya había elegido, su categoría se conserva y el panel le pide revisarla. Es una adaptación educativa de START, propuesta por el equipo, para lo que un testigo puede contar por teléfono: no es un diagnóstico, nunca recomienda la categoría negra y no cambia la flota. Para verlo en el panel, elegir **Aclaración sobre personas** y preguntar: ¿Hay personas afectadas?, ¿Qué podés ver ahora?, ¿Dónde ocurrió? y después las preguntas que sugiere el nodo START. Confirmar la categoría y preguntar **¿Estás seguro de que respira?**: el testigo se corrige y el panel pide revisar la elección. [Decisión de arquitectura](docs/ADR.md#adr-007--recomendación-start-adaptada-al-teléfono)

## Componentes y permisos

| Componente | Entradas y operaciones |
|---|---|
| Llamante | Ficha del testigo, diálogo y pregunta. Sólo produce una respuesta. |
| Extractor | Turnos ya ocurridos. Propone campo, valor, número de turno y cita literal. Puede proponer un valor desconocido con evidencia de retractación. |
| Verificador | Turnos y propuesta. Evalúa si la frase sustenta el valor para ese campo. Sólo devuelve un dictamen. |
| Asistente | Campos conocidos y pendientes. Sugiere una pregunta al operador. |
| Triaje START | Turnos ya ocurridos. Propone si la persona camina, respira y responde, con turno y cita. No elige la categoría. |
| Copiloto | Carta, pendientes, índice de la guía y estado de Georef y planes. Usa herramientas tipadas; no confirma ni aprueba. |
| Runtime | Autorización por rol, verificación de versión, turno, procedencia del hablante, presencia de cita y protección de revisión humana. |
| Almacén | Versionado optimista y transacciones SQLite. Una operación concurrente sobre una revisión anterior obtiene HTTP 409. La conversación y la carta se guardan juntas. |

El modo directo opera únicamente en el laboratorio sobre estados en memoria. Los casos de referencia y expectativas no se incluyen en los contextos enviados al modelo. La configuración offline utiliza reglas y coincidencia de palabras en el llamante. Las respuestas libres y las paráfrasis pueden quedar sin interpretar. El verificador local comparte reglas con el extractor.

## Proveedor de modelo opcional

Configurar `ECH_ALLOW_REMOTE=1`, `ECH_API_URL` (URL completa de chat completions), `ECH_MODEL` y `ECH_API_KEY` en el servidor. Para Docker, copiar `.env.example` como `.env` y completar los valores. Para ejecución directa, definir variables de entorno en las terminales correspondientes. Activar el selector de proveedor en la interfaz con `ECH_ALLOW_REMOTE=1`. La integración requiere que el servidor admita herramientas con esquemas JSON y selección de función. También se puede usar un servidor de inferencia local compatible. La variable opcional `ECH_OUTPUT_MODE=json_schema` utiliza salida restringida por esquema en servidores que la admiten; el runtime conserva las mismas validaciones. El modo predeterminado usa tool calling.

Sólo elegir este modo si se desea enviar los datos del escenario al proveedor configurado. La clave se utiliza en el backend. Las tarifas opcionales `ECH_INPUT_USD_PER_M` y `ECH_OUTPUT_USD_PER_M` permiten estimar costo en dólares por millón de tokens. Una métrica ausente se representa con null. Un rechazo de formato habilita un reintento acotado. Un fallo de transporte aborta el turno y mantiene la revisión anterior.

## Evaluación y pruebas

```sh
python -m pytest -q
python -m emergency.evaluate --output reports/local/offline.json
python -m emergency.evaluate --provider remote --scenario kiosco --output reports/local/modelo-kiosco.json
```

Evaluaciones de la segunda tanda (sin modelo usan la política offline; con `--provider remote`, el modelo configurado):

```sh
python -m emergency.cad_eval --output reports/local/cad.json                 # 9 casos de despacho
python -m emergency.skills_eval --output reports/local/skills.json           # 13 escenarios x 3 variantes
python -m emergency.triage_eval --output reports/local/triage.json             # 6 llamadas START + 6 fallos
python -m emergency.audio_eval --segments-dir reports/local/segments-medium --output reports/local/audio.json
./scripts/lab_runs.sh                                                         # todas, con el modelo del laboratorio
```

Para evaluar el copiloto con una sesión local de Codex CLI, verificá el acceso con `codex login status` y ejecutá desde la computadora anfitriona:

```sh
python -m emergency.cad_eval --provider codex --case ubicacion_ambigua --case plan_y_aprobacion --case escasez --output reports/local/cad-codex-pilot.json
```

Esta opción envía sólo los casos ficticios seleccionados y usa GPT-6.2 Sol con razonamiento bajo por defecto. [Decisión de arquitectura](docs/ADR.md#adr-008--codex-cli-como-proveedor-para-el-piloto-de-evaluación)

El comando remoto requiere configuración explícita y puede consumir recursos del proveedor. Cada diálogo tiene estados esperados incrementales: los campos omitidos conservan su valor previo y null expresa desconocido. Se comprueban cinco campos al final de cada intervención del testigo. Las comparaciones normalizan mayúsculas y espacios. Un sinónimo puede contar como diferencia literal.

El laboratorio reutiliza una misma extracción para comparar aceptación directa, controles deterministas y controles con verificación. Imputa la latencia de extracción a cada alternativa, aunque se haya ejecutado una sola vez. Se miden coincidencias, omisiones, valores no vacíos distintos del esperado y máxima duración consecutiva del error para un campo. El conjunto es pequeño y conocido. Los resultados caracterizan estos casos y el proveedor indicado.

El archivo [reports/offline.json](reports/offline.json) contiene la corrida local. Los casos de contraste incluyen una corrección, una negación y ubicaciones mencionadas en la misma frase. En los fallos inyectados la herramienta comprueba el rechazo y que la carta siga intacta. Pytest también provoca un fallo del proveedor y dos escrituras concurrentes.

La [comparación con el modelo local](reports/README.md) incluye los 13 escenarios, el consumo y los resultados por turno. Para reanudar una corrida con la misma configuración, usar `python -m emergency.suite --output reports/local/modelo-serie.json`.

## Sesiones y despliegue

El panel genera una clave aleatoria por sesión de navegador. El backend almacena su hash y restringe las lecturas y escrituras a ese espacio. En «Acceso a mi registro» se puede copiar la clave para recuperar el historial en otro navegador. La clave funciona como una credencial y debe conservarse en privado. Esta separación es para la demo y no constituye un sistema de cuentas. Para un alojamiento compartido se necesita controlar acceso y consumo en el servicio de entrada. No cargar información personal.

La propuesta formal está en [el PDF del proyecto](Propuesta%20-%20Emergency%20Call%20Harness.pdf).
