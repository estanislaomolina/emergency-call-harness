# Guion de la demo

Duración estimada: 12 minutos. Todo ocurre sobre casos ficticios o escenificados con consentimiento y una flota simulada.

## Preparación

1. Levantar Docker con STT: `ECH_STT_MODEL_FILE=<ruta>/ggml-medium.bin ECH_STT_LIVE_MODEL_FILE=<ruta>/ggml-small.bin docker compose -f compose.yaml -f compose.stt.yaml up --build -d`.
2. Para usar el modelo de la GPU del laboratorio, abrir el túnel y completar `.env` según [lab-gpu.md](lab-gpu.md), con `ECH_ALLOW_REMOTE=1`. Sin modelo, la demo funciona con reglas locales, salvo la extracción sobre audio real (paso 1).
3. Descargar el audio `espagnol_2.5` de [Multilingual Emergency Calls](https://huggingface.co/datasets/SoumiaDermouche/multilingual-emergency-calls) (Etalab 2.0; citar la fuente en pantalla).
4. Abrir el panel en una ventana limpia, para que el registro empiece vacío.

## 1. Un dato dudoso en una grabación (3 min)

1. **Audio grabado** → subir `espagnol_2.5`, idioma castellano, extractor **API de modelo**.
2. Mostrar que los segmentos empiezan sin hablante identificado y que la guía carga el nodo **Revisar un segmento ambiguo**.
3. Marcar los segmentos del testigo. En el de la dirección, el STT escribió algo como «12 entas de ti el Meximio».
4. Reproducir ese segmento, corregir el texto a «12 impasse des Tilleuls, Meximieux» y guardar.
5. Mostrar en la carta el segmento y la revisión de la que sale el dato, y en la traza `invalidate` y `reevaluate`.

Mensaje: el harness no deja que el dato viejo quede sin revisar y conserva la evidencia de cada versión.

## 2. Contradicción y guía de recepción (2 min)

1. **Operaciones** → escenario **Corrección de una altura** → iniciar.
2. Preguntar «¿Dónde ocurre?» y después «¿Podés confirmar la altura?».
3. La sugerencia pasa al nodo **Aclarar información contradictoria**. Mostrar el recorrido de nodos y su versión.

## 3. Copiloto, Georef y aprobación humana (3 min)

1. En el mismo incidente, abrir **Copiloto** → **Pedir ayuda al copiloto**. Mostrar las herramientas que usó: cargar la guía y buscar en Georef la ubicación de la carta, que devuelve un único candidato en Chascomús.
2. **Despacho simulado** → elegir el incidente. Aparece la consulta del copiloto: **confirmar el candidato**. Sólo el operador puede hacerlo.
3. Pedir de nuevo el copiloto: propone una unidad libre con su justificación (con reglas locales, la dotación de bomberos más cercana, por tratarse de humo). La flota todavía no cambia.
4. **Aprobar asignación**: recién ahí la unidad pasa a *Asignada*.

## 4. Segunda llamada y recurso ocupado (2 min)

1. Iniciar **Ubicación descartada** (humo en Galería Norte 18). Preguntar por el lugar y confirmar la ubicación a mano: Georef no tiene esa calle y devuelve candidatos con otros nombres.
2. Pedir el copiloto: no puede proponer la unidad asignada en el paso anterior; si lo intenta, el harness lo bloquea. Mostrar la tabla de flota.
3. Opcional: un tercer incidente de humo muestra que no queda ninguna dotación libre y que no se propone una ocupada.

## 5. Voz en vivo (2 min)

1. Volver a **Operaciones** → **Abrir llamada por voz**. Activar el micrófono y preguntar «¿Qué pasó?».
2. Mientras el testigo responde, empezar a hablar: la voz se corta sola. Mostrar en la traza `voice_interrupted` y los tiempos del turno.

## Cierre

Mostrar en **Laboratorio** la comparación de configuraciones y, si están disponibles, las tablas del [informe](informe.md): qué errores previno el harness, cuáles persistieron y cuánto costó.

## Ensayo automático

`python -m scripts.check_ui --url http://localhost:8501 --voice-page http://localhost:8000 --voice` recorre el panel, el copiloto, el despacho y la interrupción por voz con micrófono simulado.
