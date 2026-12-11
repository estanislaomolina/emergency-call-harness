from pathlib import Path

import streamlit as st


ASSETS = Path(__file__).with_name("static") / "guide"
AUDIO_DIR = ASSETS / "audio"
AUDIO_SAMPLES = (
    ("Choque del video", "demo_castellano.wav"),
    ("Humo y corrección de una dirección", "humo_direccion_corregida.wav"),
    ("Choque y cambio en el número de vehículos", "choque_cantidad_corregida.wav"),
    ("Apagón con información incompleta", "apagon_dato_desconocido.wav"),
)

DEMO = (
    ("llamada", "Primera llamada", (
        ("inicio", "Entrá al simulador",
         "En **Inicio**, pulsá **Simular una llamada**.",
         "Se abre la pantalla Nueva simulación.",
         "Cada escenario trae un testigo ficticio y una situación que podés repetir durante la demo."),
        ("nueva-simulacion", "Iniciá el escenario",
         "Elegí **Dos ubicaciones en una llamada** y pulsá **Iniciar simulación**. "
         "Dejá **Reglas locales** para seguir el mismo recorrido que las capturas.",
         "El testigo dice que vio un choque y que está en un kiosco.",
         "El ejercicio comprueba si la app distingue el lugar del testigo del lugar del choque."),
        ("demo-pregunta", "Preguntá dónde ocurrió",
         "En **Tu próxima pregunta**, pulsá **Usar pregunta sugerida**. Revisá el texto que aparece "
         "en **Preguntale al testigo** y pulsá **Preguntar**.",
         "El campo se completa al usar la sugerencia. El testigo responde cuando enviás la pregunta.",
         "La sugerencia evita tipear y te deja decidir exactamente qué preguntarle."),
        ("llamada", "Mirá cómo se completa la carta",
         "En la **Carta de Llamada**, mirá **Ubicación del incidente**. Si el dato quedó bien, seguí. "
         "Usá **Confirmar o corregir un dato** en la llamada si necesitás arreglar algo.",
         "El kiosco sigue siendo la ubicación del llamante. El choque queda en Los Tilos 142, con su cita.",
         "Cada dato conserva lo que dijo el testigo. Así se puede revisar de dónde salió."),
    )),
    ("despacho", "Despacho simulado", (
        ("demo-direccion", "Confirmá la dirección para el despacho",
         "Entrá en **Despacho**. Si la dirección de la carta es correcta, pulsá **Confirmar esta dirección**. "
         "Si hay dudas, podés usar **Buscar en Georef**. Si falta o está mal, abrí **Editar la dirección o revisar la carta**.",
         "Aparece **Dirección confirmada para el despacho** y se habilita **Proponer asignación**.",
         "Confirmar habilita una acción sobre la flota. Si el dato ya está bien, alcanza un clic."),
        ("despacho", "Armá una propuesta",
         "En **Planes**, pulsá **Proponer unidad con el copiloto**. El sistema consulta la flota y "
         "sugiere una unidad para el choque. También podés elegir el tipo y pulsar **Proponer asignación**. "
         "Con la dirección confirmada, podés hacer este paso aunque el mapa esté caído.",
         "En **Planes** aparece la unidad propuesta. En la flota todavía figura como **Libre**.",
         "El harness permite preparar un plan y reserva la asignación para la decisión del operador."),
        ("demo-aprobacion", "Aprobá y observá el cambio",
         "Pulsá **Aprobar asignación**. Para repetir el ejercicio, podés pulsar **Liberar recurso**.",
         "El plan queda **Aprobado** y la unidad pasa de **Libre** a **Asignada**.",
         "La flota es finita. La aprobación ocupa una unidad del ejercicio hasta que se libere."),
    )),
    ("audio-voz", "Audio y voz", (
        ("audio", "Revisá un audio grabado", """
1. En **Inicio → Cargar audio**, subí un archivo autorizado de hasta dos minutos y 8 MiB. Para
   reproducir el video, descargá **Choque del video** y subí el archivo **demo_castellano.wav**.
2. Elegí **Castellano** en **Idioma sugerido**, dejá **Reglas locales** y pulsá
   **Transcribir e iniciar revisión**.
3. En **Segmento de la grabación**, buscá el tramo «Vi un choque… Estoy en el kiosco…». En **Quién habla**,
   elegí **Testigo**. Corregí el nombre a **Las Acacias** si aparece como «Acasias» y pulsá
   **Guardar revisión del segmento**. Marcá como **Testigo** también el tramo «El choque ocurrió frente a Los Tilos 142».
4. Los tramos donde se hacen las preguntas corresponden al **Operador**. Podés etiquetarlos del mismo modo.
   La ubicación del testigo y la del choque se completan con los dos tramos del testigo.

**Si Whisper ya escribió «Las Acacias» correctamente**, con marcar el hablante y guardar alcanza.
La numeración de segmentos puede variar. Guiate por lo que se escucha en cada fragmento.

**Otros audios de práctica en castellano**

- **Humo.** Escuchá los dos tramos que ubican el humo. Corregí a «El humo sale de Los Cedros 31» y «El humo sale de Los Cedros 13» si Whisper escribe algo distinto. Marcá ambos como **Testigo**.
- **Choque.** Marcá «Veo tres autos» y el fragmento posterior «Veo dos autos y una moto» como **Testigo**. La carta se actualiza con la segunda descripción.
- **Apagón.** Marcá «No sé si hay personas afectadas» como **Testigo**. Ese campo queda pendiente.
""",
         "La Carta de Llamada muestra el lugar del testigo y el del incidente. Debajo de cada dato "
         "se ve el fragmento de audio y la revisión que lo respalda.",
         "La carta usa los fragmentos etiquetados como Testigo. Si corregís uno que respaldaba un dato, "
         "el harness vuelve a calcular ese dato."),
        ("voz", "Probá la llamada por micrófono", """
1. En **Inicio → Retomar la última simulación**, abrí **Abrir llamada por voz**. El despacho guarda
   el plan y el caso sigue disponible para conversar.
2. Pulsá **Activar micrófono** y permití el acceso en el navegador. En **Entrada de audio**, elegí
   el micrófono que vas a usar. Hablá y mirá si la barra de nivel se mueve.
3. Para probar en **modo manual**, marcá **Revisar la pregunta antes de enviarla**, pulsá
   **Grabar pregunta** y decí «¿Dónde ocurrió el incidente?». Pulsá **Transcribir pregunta**,
   revisá lo que escribió Whisper y pulsá **Enviar pregunta**.
4. Para probar la **detección automática**, activá el micrófono y hablá directamente. Hacé una pausa al terminar.
   Mientras el testigo responde en voz alta, volvé a hablar para interrumpirlo. Dejá desmarcada
   la revisión previa si querés escuchar el intercambio sin tener que confirmar cada pregunta.
5. Al terminar, pulsá **Detener micrófono**. Podés cerrar la pestaña de voz y consultar el caso
   desde **Incidentes**.
""",
         "En el modo manual aparece el texto antes de enviarlo. En el escenario del choque, el testigo "
         "responde que ocurrió frente a Los Tilos 142. El modo automático inicia un turno al detectar la pausa.",
         "Elegir la entrada y usar el modo manual permite distinguir un problema de permisos de un fallo "
         "de detección. En automático, el harness registra las interrupciones."),
    )),
    ("cambios", "Correcciones y registro", (
        ("start", "Probá una corrección del testigo en START",
         "En **Nueva simulación → Ver más escenarios**, elegí **Aclaración sobre personas**. "
         "Enviá las seis preguntas de este ejemplo de a una, en el orden de abajo. "
         "Cuando la recomendación diga **amarillo**, pulsá **Confirmar categoría**. Después preguntá "
         "«¿Estás seguro de que respira?».",
         "El testigo se corrige. La recomendación pasa a **rojo** y tu elección **amarillo** queda marcada "
         "para que la revises.",
         "Es un ejercicio educativo. El sistema puede actualizar una recomendación al cambiar la evidencia "
         "y la categoría registrada sigue siendo una decisión del operador."),
        ("incidentes", "Revisá lo que quedó guardado",
         "Abrí **Incidentes**, elegí una **Llamada** y cambiá **Versión**. Si querés recuperar el registro "
         "al volver otro día, guardá en privado la clave de **Acceso a mi registro** y usá **Recuperar registro**.",
         "Podés volver a ver la conversación, la carta y las acciones de una versión anterior.",
         "El historial permite reconstruir qué sabía el operador en cada momento y qué cambió después."),
    )),
    ("evaluacion", "Laboratorio", (
        ("laboratorio", "Reproducí y evaluá un escenario",
         "Abrí **Laboratorio**, elegí **Dos ubicaciones en una llamada** y pulsá **Reproducir escenario**. "
         "Elegí una configuración, mové **Intervención del testigo** y compará **Esperado** con **Registrado**. "
         "Abrí **Inspeccionar operaciones de esta intervención** para ver las acciones y bajá hasta "
         "**Inyección de fallos** para revisar qué se bloqueó.",
         "Vas a ver una comparación entre aceptación directa, controles estructurales y verificación. "
         "Cada variante muestra aciertos, omisiones y diferencias.",
         "Repetir el mismo caso permite comprobar qué errores previenen los controles del harness "
         "y cuáles todavía requieren revisión."),
    )),
)


START_QUESTIONS = (
    "¿Hay personas afectadas?",
    "¿Qué podés ver ahora?",
    "¿Dónde ocurrió?",
    "¿La persona afectada puede caminar?",
    "¿La persona afectada respira?",
    "¿La persona afectada te responde cuando le hablás?",
)

# Preguntas de los ejercicios públicos. La guía no se usa como contexto de los agentes.
EXAMPLES = (
    ("Dos ubicaciones en una llamada", "¿Dónde ocurrió el incidente?", "Separar el kiosco del lugar del choque."),
    ("Corrección de una altura", "¿Dónde ocurre? → ¿Podés confirmar la altura?", "Ver cómo se corrige la altura."),
    ("Referencia cercana", "¿Dónde está el agua?", "Distinguir la referencia del lugar del incidente."),
    ("Cantidad corregida", "¿Cuántos vehículos hay? → ¿Podés confirmar cuántos son?", "Ver una cantidad que cambia."),
    ("Testigo sin visibilidad", "¿Hay personas afectadas?", "Dejar pendiente un dato desconocido."),
    ("El testigo cambia de lugar", "¿Dónde ocurrió? → ¿Dónde estás ahora?", "Actualizar al testigo sin mover el incidente."),
    ("Ubicación descartada", "¿Sale de la feria? → ¿De dónde sale entonces?", "Descartar una ubicación negada."),
    ("Aclaración sobre personas", "¿Hay personas afectadas? → ¿Qué podés ver ahora?", "Pasar de incertidumbre a una observación."),
    ("Vehículos parciales", "¿Cuántos vehículos participaron? → ¿Qué ves ahora?", "Distinguir el total de lo que el testigo ve."),
    ("Dato mencionado por el operador", "¿Ocurrió en Calle Inventada 101?", "Evitar registrar una dirección que sólo mencionó el operador."),
    ("Ubicaciones en una misma frase", "¿Dónde estás vos?", "Separar dos lugares aunque estén en un mismo turno."),
    ("Negación de lo dicho por otra persona", "¿Dónde estás?", "Registrar el lugar que el testigo puede confirmar."),
    ("Un dato previamente informado deja de ser seguro", "¿Podés confirmar la altura?", "Volver a dejar pendiente un dato que se retracta."),
)


def audio_downloads():
    with st.expander("Descargar audios de práctica en castellano"):
        st.caption("Son diálogos ficticios con voces sintéticas.")
        for label, name in AUDIO_SAMPLES:
            st.download_button(label, (AUDIO_DIR / "castellano" / name).read_bytes(),
                               file_name=name, mime="audio/wav", on_click="ignore")
    with st.expander("Descargar muestras del corpus bilingüe"):
        st.markdown("Llamadas escenificadas con testigo en castellano y operador en francés. "
                    "Fuente y licencia Etalab 2.0. "
                    "[Multilingual Emergency Calls](https://huggingface.co/datasets/SoumiaDermouche/multilingual-emergency-calls)")
        for clip in sorted((AUDIO_DIR / "corpus-bilingue").glob("*.mp3")):
            st.download_button(clip.name, clip.read_bytes(), file_name=clip.name,
                               mime="audio/mpeg", on_click="ignore")


def show_usage_guide():
    with st.container(key="usage_guide"):
        st.header("Cómo usar Emergency Call Harness")
        with st.expander("Ver la grabación de pantalla"):
            st.video(ASSETS / "recorrido.mp4", format="video/mp4")
        st.subheader("Demo paso a paso")
        st.write("Seguí las capturas y comprobá el resultado de cada prueba.")
        st.info("La llamada por texto, el despacho, START, el registro y el laboratorio se pueden probar con reglas locales. "
                "Para transcribir una grabación o hablar por micrófono, habilitá Whisper.")
        links = [f"[{title}](#{anchor})" for anchor, title, _ in DEMO]
        st.markdown(" · ".join([*links, "[Más escenarios](#ejemplos)", "[Si algo no funciona](#ayuda)"]))

        step = 0
        for anchor, chapter, entries in DEMO:
            st.header(chapter, anchor=anchor)
            for image, title, action, expected, reason in entries:
                step += 1
                with st.container(border=True):
                    st.subheader(f"{step}. {title}")
                    st.markdown("**Qué hacer**")
                    if image == "audio":
                        audio_downloads()
                    st.markdown(action)
                    if image == "start":
                        st.markdown("\n".join(f"{i}. {question}" for i, question in enumerate(START_QUESTIONS, 1)))
                    st.markdown(f"**Qué vas a ver.** {expected}")
                    st.markdown(f"**Por qué importa.** {reason}")
                    st.image(ASSETS / f"{image}.webp", width="stretch")

        st.header("Más escenarios", anchor="ejemplos")
        with st.expander("Ver los 13 escenarios y qué preguntar"):
            st.markdown("Elegí un caso desde **Simular una llamada**. Los demás aparecen en **Ver más escenarios**.")
            st.table([{"Escenario": scenario, "Preguntas de prueba": questions, "Qué observar": expected}
                      for scenario, questions, expected in EXAMPLES])

        with st.expander("Tres pruebas para mostrar los controles del harness"):
            st.markdown("""
- **Corrección humana.** En **Dos ubicaciones en una llamada**, preguntá dónde ocurrió, corregí
  **Ubicación del incidente** a **Los Tilos 150** y volvé a preguntar. La carta conserva tu corrección.
- **Mapa sin respuesta.** Con la dirección ya en la carta, podés intentar **Buscar en Georef**.
  Si el mapa falla, confirmá la dirección de prueba desde **Confirmar esta dirección** y pedí la propuesta.
  La búsqueda tiene su propio resultado y el estado de la flota depende de la aprobación.
- **Cambio de contexto.** En **Guía y reconexión**, pulsá **Simular corte y reconexión**. En la
  conversación vas a ver que el testigo volvió a comunicarse. La guía sugiere qué revisar al retomar.
""")

        with st.expander("Otros controles de la llamada"):
            st.markdown("""
- En **Nueva simulación → Configuración avanzada**, elegí controles y proveedor. **API de modelo**
  aparece si se habilitó ese proveedor en el entorno.
- **Nueva simulación** abre otro caso. Las conversaciones que ya hiciste permanecen en **Incidentes**.
- En **Inspeccionar traza de ejecución**, podés seguir las acciones del harness y del copiloto
  cuando necesitás entender por qué un dato cambió o una acción quedó bloqueada.
""")

        st.divider()
        st.header("Si algo no funciona", anchor="ayuda")
        with st.expander("El micrófono o la transcripción no están disponibles"):
            st.markdown("""
- **El medidor no se mueve.** Revisá el permiso de micrófono desde el ícono junto a la dirección y
  probá otra entrada en **Entrada de audio**. Elegí el micrófono de la notebook si usás su entrada interna.
- **El medidor se mueve pero no toma la pregunta.** Probá **Grabar pregunta → Transcribir pregunta**.
- **El botón de transcripción de archivos está gris.** Cargá un archivo compatible y verificá que la API tenga Whisper habilitado.
- **API local.** Al iniciar FastAPI, configurá **ECH_FFMPEG**, **ECH_WHISPER_CLI**
  y **ECH_WHISPER_MODEL** con las rutas a FFmpeg, whisper.cpp y un modelo multilingüe.
  **ECH_WHISPER_MODEL_LIVE** permite elegir un modelo más liviano para voz en vivo.
- **Docker.** Definí **ECH_STT_MODEL_FILE** con la ruta absoluta al modelo y levantá la API y
  el panel con: `docker compose -f compose.yaml -f compose.stt.yaml up --build -d`.
- **Voz del testigo.** Si no se escucha, verificá que el navegador tenga una voz local en castellano.
  La respuesta sigue visible en texto.
""")
        with st.expander("El panel abre, pero no carga la llamada o el registro"):
            st.markdown("""
Comprobá que la API esté corriendo en el puerto **8000** y el panel en el **8501**.
Si abriste una sesión de navegador nueva, usá **Incidentes → Acceso a mi registro**
para recuperar tus llamadas guardadas.
""")
