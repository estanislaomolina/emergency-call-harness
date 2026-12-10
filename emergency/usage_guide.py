from pathlib import Path

import streamlit as st


ASSETS = Path(__file__).with_name("static") / "guide"

SECTIONS = (
    ("inicio", "Empezar", """
Desde **Inicio**, elegí **Simular una llamada** para practicar como operador o **Cargar audio**
para revisar una grabación. Los casos de la aplicación son ejercicios. Usá datos ficticios
o grabaciones autorizadas y evitá compartir la clave de tu registro.
""", "Inicio del panel con los accesos para simular, cargar audio, consultar incidentes, despachar y evaluar."),
    ("nueva-simulacion", "Configurar una simulación", """
1. Elegí **Simular una llamada**. Para empezar, usá **Dos ubicaciones en una llamada**.
2. Abrí **Ver más escenarios** si buscás un ejercicio específico, como **Aclaración sobre personas**.
3. Si necesitás cambiar el proveedor o los controles, abrí **Configuración avanzada**.
   **Reglas locales** funciona con la instalación básica. **API de modelo** aparece cuando se habilita
   ese proveedor en el entorno.
4. Pulsá **Iniciar simulación**. El testigo ficticio abre la conversación.
""", "Formulario de nueva simulación con escenarios y controles avanzados."),
    ("llamada", "Entrevistar al testigo y revisar la carta", """
1. En **Entrada del operador**, elegí **Texto**. Escribí «¿Dónde ocurrió el incidente?» en
   **Preguntale al testigo** y pulsá **Preguntar**.
2. Compará **Conversación** con **Carta de Llamada**. En el primer escenario, la carta distingue
   el kiosco donde está el testigo del lugar del choque. Debajo de cada dato extraído aparece su cita.
3. Para fijar un dato, abrí **Confirmar o corregir un dato**, elegí el campo y pulsá
   **Guardar revisión humana**. Dejá el valor vacío si sigue siendo desconocido.
4. Abrí **Copiloto → Pedir ayuda al copiloto** si querés una pregunta sugerida o consultar qué
   herramientas usó. Para explorar la guía, probá **Simular corte y reconexión**.
5. Al pie de la pantalla, **Inspeccionar traza de ejecución** muestra las acciones del harness,
   incluida la protección de una corrección del operador.

**Probar START.** En **Aclaración sobre personas**, preguntá si hay personas afectadas, qué ve
el testigo y dónde ocurrió. Seguí las preguntas del panel sobre si la persona camina, respira y
responde. Confirmá una categoría y preguntá «¿Estás seguro de que respira?». La recomendación se
recalcula con la corrección del testigo y tu elección queda marcada para revisión.
""", "Conversación por texto y Carta de Llamada con la ubicación del choque vinculada a su evidencia."),
    ("voz", "Hablar por micrófono", """
Para transcribir necesitás **Whisper habilitado en la API local** y permitir el micrófono en el
navegador. Para escuchar al testigo necesitás una voz en castellano instalada en el navegador o el sistema.

- **Voz en vivo.** Dentro de una simulación, abrí **Abrir llamada por voz** y pulsá
  **Activar micrófono**. Vos hablás como operador y el simulador responde como testigo.
  Hacé una pregunta y esperá la respuesta. Si hablás mientras responde, se interrumpe la voz
  del testigo y la app toma tu nueva pregunta. El micrófono queda activo hasta que lo detengas
  o cierres la página. Podés marcar **Revisar la pregunta antes de enviarla**.
- **Por turnos.** En la pantalla de la conversación, elegí **Micrófono**. Grabá una pregunta,
  revisá la transcripción y enviala. Usá **Escuchar testigo** para oír la respuesta.

Si el micrófono no está disponible, podés usar **Pregunta escrita** en la página de voz o
volver a **Texto** en la conversación.
""", "Página de llamada por voz con controles de micrófono, opción de revisar y entrada escrita."),
    ("audio", "Analizar una grabación", """
1. En **Inicio**, pulsá **Cargar audio**. Seleccioná un WAV, MP3, M4A, OGG o FLAC de hasta dos
   minutos y 8 MiB. Elegí el idioma sugerido y pulsá **Transcribir e iniciar revisión**.
2. Elegí un **Segmento de la grabación** para escucharlo. En **Quién habla**, marcá **Testigo**
   u **Operador** según corresponda. La carta usa los segmentos marcados como **Testigo**.
3. Si la transcripción tiene un error, corregí el **Texto del segmento** y pulsá
   **Guardar revisión del segmento**. La carta reevalúa los datos que dependían del fragmento
   y muestra el segmento y la revisión usados como evidencia.

Si el botón de transcripción aparece deshabilitado, verificá que hayas cargado un archivo
y que la API tenga Whisper configurado. Con Docker, el README describe cómo levantar
la variante con transcripción mediante **compose.stt.yaml**.
""", "Pantalla de carga de audio con selección de archivo, idioma y extractor."),
    ("incidentes", "Consultar y recuperar incidentes", """
1. Abrí **Incidentes**, elegí una **Llamada** y seleccioná una **Versión** para consultar
   la conversación, la carta guardada y su historial.
2. Dentro de **Acceso a mi registro**, copiá tu clave si querés reabrir tus llamadas más adelante.
   Tratala como privada.
3. Para recuperar un registro anterior, pegá su clave y pulsá **Recuperar registro**.

Si querés volver a la última simulación en curso, andá a **Inicio → Volver a la llamada en curso**.
""", "Registro de un incidente ficticio con el selector de versión y la carta guardada."),
    ("despacho", "Confirmar una ubicación y asignar una unidad ficticia", """
1. Abrí **Despacho** y seleccioná el **Incidente**. En **Ubicación del incidente**, pulsá
   **Buscar en Georef**. Si aparece un candidato correcto, seleccionalo y pulsá **Confirmar candidato**.
2. Si la búsqueda es ambigua o falla, abrí **Revisar carta o confirmar ubicación manualmente**,
   elegí el campo **Ubicación del incidente** y pulsá **Guardar revisión humana**.
   Usá una dirección de prueba.
3. Con una ubicación confirmada, elegí el **Tipo de unidad ficticia** y pulsá **Proponer asignación**.
   También podés abrir **Copiloto → Pedir ayuda al copiloto** para que sugiera una unidad libre.
4. En **Planes**, revisá la propuesta y pulsá **Aprobar asignación** o **Rechazar**.
   La unidad pasa a **Asignada** con tu aprobación. **Liberar recurso** la devuelve a la flota.
5. Si cambia la carta y la aprobación queda deshabilitada, revisá el dato que cambió y generá
   una propuesta nueva.
""", "Despacho simulado con ubicación confirmada, flota y una asignación que espera aprobación."),
    ("laboratorio", "Reproducir y evaluar un escenario", """
1. Abrí **Laboratorio**, seleccioná un caso y pulsá **Reproducir escenario**.
2. Compará las tres configuraciones: aceptación directa, controles estructurales y controles con verificador.
   La tabla resume aciertos, omisiones y discrepancias.
3. Elegí la configuración y mové **Intervención del testigo** para comparar **Esperado** con
   **Registrado**. Abrí **Inspeccionar operaciones de esta intervención** para revisar la traza.
4. Bajá hasta **Inyección de fallos** para ver qué operaciones se probaron y si la carta quedó protegida.
""", "Resultados del laboratorio con comparación de configuraciones y selección de un turno."),
)


def show_usage_guide():
    with st.container(key="usage_guide"):
        st.header("Cómo usar Emergency Call Harness")
        st.caption("Guía de la simulación, desde la primera llamada hasta la evaluación.")
        links = [f"[{title}](#{anchor})" for anchor, title, _, _ in SECTIONS]
        st.markdown(" · ".join([*links, "[Si algo no funciona](#ayuda)"]))
        for anchor, title, instructions, caption in SECTIONS:
            st.divider()
            st.header(title, anchor=anchor)
            st.markdown(instructions)
            st.image(ASSETS / f"{anchor}.webp", caption=caption, width="stretch")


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
