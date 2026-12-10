from pathlib import Path

import streamlit as st


ASSETS = Path(__file__).with_name("static") / "guide"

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
        ("audio", "Revisá un audio grabado",
         "En **Inicio**, entrá a **Cargar audio**, elegí una grabación autorizada de hasta dos minutos y 8 MiB "
         "y pulsá **Transcribir e iniciar revisión**. Seleccioná un **Segmento de la grabación**, escuchalo "
         "y elegí **Quién habla**. Si el texto está mal, corregilo y pulsá **Guardar revisión del segmento**. "
         "Para reproducir el caso del equipo, usá la grabación escenificada **espagnol_1.1** "
         "(testigo en castellano y operador en francés). Para un audio enteramente en castellano, "
         "cargá tu propia grabación de práctica y elegí **Castellano**. Con el caso del equipo, "
         "marcá los segmentos 3 y 5 como **Testigo** y corregí el segmento 3 de "
         "«Estoy en Boulogne-Brest» a «Estoy en Bourg-en-Bresse». "
         "[Abrir el corpus de audio](https://huggingface.co/datasets/SoumiaDermouche/multilingual-emergency-calls)",
         "La revisión muestra el segmento y su marca de tiempo. En el ejemplo del equipo, "
         "la ubicación del llamante cambia a **Bourg-en-Bresse** después de guardar.",
         "La carta usa los fragmentos del testigo. Si cambia la transcripción que respalda un dato, "
         "el harness vuelve a evaluarlo."),
        ("voz", "Probá la llamada por micrófono",
         "Para practicar con el caso del choque, elegí **Inicio → Retomar la última simulación**. "
         "Aprobar el despacho guarda el plan y podés seguir con la entrevista del mismo caso. "
         "Pulsá **Abrir llamada por voz** y **Activar micrófono**. Elegí la entrada de tu compu "
         "y comprobá que la barra de nivel se mueva. Preguntá «¿Qué pasó?» y hacé una pausa. "
         "Si no toma la pregunta, pulsá **Grabar pregunta**, hablá y pulsá **Transcribir pregunta**. "
         "Para probar una interrupción, hablá mientras responde el testigo. Cuando termines, pulsá "
         "**Detener micrófono** y cerrá la pestaña de voz. El caso queda guardado en **Incidentes**. "
         "Para revisar una pregunta antes de enviarla, usá la casilla de la página "
         "de voz o elegí **Micrófono** dentro de la conversación para grabar por turnos.",
         "La aplicación corta la respuesta del testigo y toma tu nueva pregunta. Con Whisper "
         "deshabilitado podés probar el mismo testigo con **Pregunta escrita**.",
         "Una llamada puede tener interrupciones. El harness registra el corte y evita guardar "
         "como completo un turno cuya generación se canceló."),
    )),
    ("cambios", "Correcciones y registro", (
        ("start", "Probá una corrección del testigo en START",
         "En **Nueva simulación → Ver más escenarios**, elegí **Aclaración sobre personas**. Preguntá "
         "«¿Hay personas afectadas?», «¿Qué podés ver ahora?» y «¿Dónde ocurrió?». En **Recomendación START**, "
         "preguntá si puede caminar, si respira y si responde cuando le hablás. Confirmá **amarillo** "
         "y después preguntá «¿Estás seguro de que respira?».",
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


def show_usage_guide():
    with st.container(key="usage_guide"):
        st.header("Cómo usar Emergency Call Harness")
        st.subheader("Demo paso a paso")
        st.write("Seguí la demostración de principio a fin. En cada paso vas a ver qué tocar, qué aparece y por qué importa.")
        st.info("La llamada por texto, el despacho, START, el registro y el laboratorio se pueden probar con reglas locales. "
                "Para transcribir una grabación o hablar por micrófono, habilitá Whisper.")
        links = [f"[{title}](#{anchor})" for anchor, title, _ in DEMO]
        st.markdown(" · ".join([*links, "[Si algo no funciona](#ayuda)"]))

        step = 0
        for anchor, chapter, entries in DEMO:
            st.header(chapter, anchor=anchor)
            for image, title, action, expected, reason in entries:
                step += 1
                with st.container(border=True):
                    st.subheader(f"{step}. {title}")
                    st.markdown(f"**Qué hacer.** {action}")
                    st.markdown(f"**Qué vas a ver.** {expected}")
                    st.markdown(f"**Por qué importa.** {reason}")
                    st.image(ASSETS / f"{image}.webp", width="stretch")

        with st.expander("Otros controles de la llamada"):
            st.markdown("""
- En **Nueva simulación → Configuración avanzada**, elegí controles y proveedor. **API de modelo**
  aparece si se habilitó ese proveedor en el entorno.
- **Nueva simulación** abre otro caso. Las conversaciones que ya hiciste permanecen en **Incidentes**.
- En **Guía y reconexión**, usá **Simular corte y reconexión** para practicar qué preguntar cuando
  vuelve a conectarse el testigo. La guía cambia de paso según lo que pasa en la conversación.
- En **Inspeccionar traza de ejecución**, podés seguir las acciones del harness y del copiloto
  cuando necesitás entender por qué un dato cambió o una acción quedó bloqueada.
""")

        st.divider()
        st.header("Si algo no funciona", anchor="ayuda")
        with st.expander("El micrófono o la transcripción no están disponibles"):
            st.markdown("""
- **Permisos del navegador.** Al activar el micrófono, permití el acceso. Si ya lo rechazaste,
  revisá los permisos del sitio desde el ícono junto a la dirección.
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
