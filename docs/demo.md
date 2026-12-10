# Guion de la demo

Duración estimada: 12 minutos. Todo ocurre sobre casos ficticios o escenificados con consentimiento y una flota simulada.

## Preparación

1. Levantar Docker con STT: `ECH_STT_MODEL_FILE=<ruta>/ggml-medium.bin ECH_STT_LIVE_MODEL_FILE=<ruta>/ggml-small.bin docker compose -f compose.yaml -f compose.stt.yaml up --build -d`.
2. Para usar el modelo de la GPU del laboratorio, abrir el túnel y completar `.env` según [lab-gpu.md](lab-gpu.md), con `ECH_ALLOW_REMOTE=1`. Sin modelo, la demo funciona con reglas locales, salvo la extracción sobre audio real (paso 1).
3. Descargar el audio `espagnol_2.5` de [Multilingual Emergency Calls](https://huggingface.co/datasets/SoumiaDermouche/multilingual-emergency-calls) (Etalab 2.0; citar la fuente en pantalla).
4. Abrir el panel en una ventana limpia, para que el registro empiece vacío.

## 1. Un dato dudoso en una grabación (3 min)

1. **Inicio** → **Cargar audio** → subir `espagnol_2.5`, idioma castellano, extractor **API de modelo**.
2. Mostrar que los segmentos empiezan sin hablante identificado y que la guía carga el nodo **Revisar un segmento ambiguo**.
3. Marcar los segmentos del testigo. En el de la dirección, el STT escribió algo como «12 entas de ti el Meximio».
4. Reproducir ese segmento, corregir el texto a «12 impasse des Tilleuls, Meximieux» y guardar.
5. Mostrar en la carta el segmento y la revisión de la que sale el dato, y en la traza `invalidate` y `reevaluate`.

**Sin modelo (reglas locales):** usar `espagnol_1.1`. El STT medium transcribe la ciudad del testigo, Bourg-en-Bresse, como «Estoy en Boulogne-Brest», que es otra ciudad, y las reglas la registran como **Ubicación del llamante** desde el segmento 3. Marcar como testigo los segmentos 3 y 5, escuchar el segmento 3, corregirlo a «Estoy en Bourg-en-Bresse.» y guardar. La traza muestra `invalidate` (revisión 1 a 2) y `reevaluate` con el cambio «Boulogne-Brest» a «Bourg-en-Bresse». Recorrido verificado el 2026-12-05 por la API con los segmentos de whisper.cpp medium. En la misma grabación, la calle «rue des Roseaux» sale como «Rue de Rousseau», pero las reglas no extraen esa frase: mostrarlo sólo con modelo.

Mensaje: el harness no deja que el dato viejo quede sin revisar y conserva la evidencia de cada versión.

- **Error:** el STT cambió una ciudad por otra que existe.
- **Freno del harness:** el dato queda atado a su segmento y se invalida cuando el segmento cambia.
- **Decisión del operador:** escuchar el audio y escribir lo que realmente se dijo.

## 2. Contradicción y guía de recepción (2 min)

1. **Inicio** → **Simular una llamada** → escenario **Corrección de una altura** → iniciar.
2. Preguntar «¿Dónde ocurre?» y después «¿Podés confirmar la altura?».
3. La sugerencia pasa al nodo **Aclarar información contradictoria**. Mostrar el recorrido de nodos y su versión.

## 2 bis. Recomendación START y corrección del testigo (2 min)

1. **Inicio** → **Simular una llamada** → **Ver más escenarios** → **Aclaración sobre personas**. Preguntar «¿Hay personas afectadas?», «¿Qué podés ver ahora?» y «¿Dónde ocurrió?».
2. Seguir las preguntas del nodo **Recomendación START**: camina, respira, responde. El panel recomienda **amarillo** y muestra la cita de cada respuesta.
3. Confirmar amarillo. Preguntar «¿Estás seguro de que respira?»: el testigo se corrige.
4. El panel avisa que el testigo cambió un dato después de la elección: la recomendación pasa a **rojo**, pero la categoría elegida sigue en amarillo hasta que el operador la revise. Elegir rojo.

- **Error:** una recomendación basada en un dato que el testigo después corrigió.
- **Freno del harness:** registra el cambio (`triage_change`), recalcula la recomendación y no toca la elección del operador.
- **Decisión del operador:** revisar y elegir la categoría final. Es una adaptación educativa propuesta por el equipo; no es un diagnóstico.

## 3. Copiloto, Georef y aprobación humana (3 min)

1. Desde la llamada **Corrección de una altura**, abrir **Despacho** → **Buscar en el mapa con el copiloto**. Mostrar las herramientas que usó: cargar la guía y buscar en Georef la ubicación de la carta, que devuelve un único candidato en Chascomús.
2. **Despacho** → elegir el incidente. Si Georef encontró un candidato correcto, usar **Confirmar candidato**. Si la dirección de la carta ya es correcta, usar **Confirmar esta dirección**. Sólo el operador puede hacerlo.
3. Pulsar **Proponer unidad con el copiloto**: propone una unidad libre con su justificación (con reglas locales, la dotación de bomberos más cercana, por tratarse de humo). La flota todavía no cambia.
4. **Aprobar asignación**: recién ahí la unidad pasa a *Asignada*.

## 4. Segunda llamada y recurso ocupado (2 min)

1. Iniciar **Ubicación descartada** (humo en Galería Norte 18). Preguntar por el lugar y confirmar la ubicación a mano: Georef no tiene esa calle y devuelve candidatos con otros nombres.
2. Pedir el copiloto: no puede proponer la unidad asignada en el paso anterior; si lo intenta, el harness lo bloquea. Mostrar la tabla de flota.
3. Opcional: un tercer incidente de humo muestra que no queda ninguna dotación libre y que no se propone una ocupada.

## 5. Voz en vivo (2 min)

1. Desde **Inicio**, elegir **Retomar la última simulación** → **Abrir llamada por voz**. Activar el micrófono y preguntar «¿Qué pasó?».
2. Mientras el testigo responde, empezar a hablar: la voz se corta sola. Mostrar en la traza `voice_interrupted` y los tiempos del turno.

## Cierre

Para cada momento, decir qué error apareció, qué frenó el harness y qué tuvo que decidir el operador. Mostrar en **Laboratorio** la comparación de configuraciones y, si están disponibles, las tablas del [informe](informe.md): qué errores previno el harness, cuáles persistieron y cuánto costó.

## Ensayo automático

`python -m scripts.check_ui --url http://localhost:8501 --voice-page http://localhost:8000 --voice` recorre el panel, el copiloto, el despacho y la interrupción por voz con micrófono simulado.
