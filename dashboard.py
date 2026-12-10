import os
from html import escape
from time import perf_counter
import secrets
from urllib.parse import quote

import httpx
import streamlit as st

from emergency.contracts import LABELS
from emergency.usage_guide import show_usage_guide

st.set_page_config(page_title="Emergency Call Harness", page_icon="🎧", layout="wide")
BASE = os.getenv("ECH_BACKEND", "http://127.0.0.1:8000").rstrip("/")
# Address of the same API as seen from the operator's browser (voice page).
PUBLIC_API = os.getenv("ECH_PUBLIC_API", "http://localhost:8000").rstrip("/")
if "workspace" not in st.session_state:
    st.session_state.workspace = secrets.token_urlsafe(32)


@st.cache_resource
def backend_client(base_url):
    return httpx.Client(base_url=base_url, timeout=600, trust_env=False)


def api(method, path, *, warn_status=(), **kwargs):
    try:
        response = backend_client(BASE).request(
            method, path, headers={"X-Workspace": st.session_state.workspace}, **kwargs)
        if response.status_code in warn_status:
            st.warning(response.json().get('detail', 'No se pudo completar la consulta.'))
            return None
        if not response.is_success:
            st.error(f"Solicitud rechazada ({response.status_code}). {response.json().get('detail', '')}")
            st.stop()
        return response.json()
    except (httpx.HTTPError, ValueError):
        st.error("No se pudo completar la comunicación con la API. Podés volver a intentarlo.")
        st.stop()


def show_card(state):
    for field, label in LABELS.items():
        entry = state["card"].get(field)
        value = entry["value"] if entry and entry["value"] else "Pendiente"
        st.text(f"{label} · {value}")
        if entry and entry["source"] == "operator":
            st.caption("Revisado por el operador")
        elif entry:
            segment_list = state.get("audio_segments", [])
            if segment_list and entry["turn"]:
                segment = segment_list[entry["turn"] - 1]
                revision = entry.get("segment_revision") or segment["revision"]
                st.caption(f"Segmento {segment['id']} · revisión {revision} · "
                           f"{segment['start_ms']/1000:.1f}–{segment['end_ms']/1000:.1f} s · {entry['quote']}")
            else:
                st.caption(f"Turno {entry['turn']} · {entry['quote']}")


def edit_card(sid, state):
    with st.expander("Confirmar o corregir un dato"):
        field = st.selectbox("Campo", list(LABELS), format_func=LABELS.get)
        entry = state["card"].get(field) or {}
        with st.form("edit_"+sid+"_"+field+"_"+str(state["version"])):
            value = st.text_input("Valor revisado (vacío si es desconocido)", entry.get("value") or "", max_chars=250)
            if st.form_submit_button("Guardar revisión humana"):
                api("POST", f"/sessions/{sid}/corrections", json={"version": state["version"], "field": field, "value": value})
                st.rerun()


def show_turns(state):
    for i, turn in enumerate(state["turns"], 1):
        role = {"operator":"Operador", "caller":"Testigo", "unknown":"Sin identificar"}[turn["role"]]
        st.caption(f"{i} · {role}")
        st.text(turn["text"])


def show_skill(sid, state, *, show_question=True):
    if show_question and state["question"]:
        st.caption("Sugerencia · " + state["question"])
    skill = api("GET", f"/sessions/{sid}/skill")
    if skill:
        prefix = "START" if skill["id"] == "start" else f"NENA § {skill['section']}"
        st.link_button(f"{prefix} · {skill['title']}", skill["source"])
        if skill["path"]:
            st.caption("Recorrido de skills · " + " · ".join(skill["path"]) + f" · {skill['version']}")


def triage_panel(sid, state):
    info = api("GET", f"/sessions/{sid}/triage")
    if not info["applies"] and not info["confirmed"]:
        return
    with st.expander("Recomendación START", expanded=True):
        st.caption("Recomendación educativa a partir de lo que dice el testigo: camina, respira y responde. "
                   "No es un diagnóstico. La categoría la decide el operador.")
        labels = {"walks": "Camina", "breathes": "Respira", "responds": "Responde cuando le hablan"}
        for sign, entry in info["signs"].items():
            origin = f"turno {entry['turn']} · «{entry['quote']}»" if entry.get("turn") else "operador"
            st.text(f"{labels[sign]}: {entry['value']} · {origin}")
        rec = info["recommendation"]
        names = {"verde": "Verde · puede esperar", "amarillo": "Amarillo · diferible", "rojo": "Rojo · inmediato"}
        if rec["category"]:
            st.markdown(f"**Recomendada:** {names[rec['category']]}")
        else:
            st.markdown("**Sin determinar.** Falta preguntar: " + (rec["question"] or ""))
        signs_text = {"walks": "Camina", "breathes": "Respira", "responds": "Responde"}
        changes = [signs_text.get(c.split(":")[0], c) + ":" + c.split(":", 1)[1] for c in info["changes"]]
        if info["needs_review"]:
            st.warning("El testigo cambió un dato después de tu elección: " + "; ".join(changes) +
                       ". Tu categoría se mantiene hasta que la revises.")
        elif changes:
            st.info("El testigo corrigió: " + "; ".join(changes) + ". La recomendación se recalculó.")
        if info["confirmed"]:
            st.success("Categoría elegida por el operador: " + names[info["confirmed"]])
        options = list(names)
        default = options.index(rec["category"]) if rec["category"] else None  # no preselection without data
        with st.form(f"triage-{sid}-{state['version']}"):
            choice = st.radio("Categoría", options, index=default, format_func=names.get, horizontal=True)
            if st.form_submit_button("Confirmar categoría"):
                if choice is None:
                    st.warning("Elegí una categoría.")
                else:
                    api("POST", f"/sessions/{sid}/triage", json={"version": state["version"], "category": choice})
                    st.rerun()


COPILOT_MESSAGES = {
    "load_skill": "Consultó el paso correspondiente de la guía.",
    "geocode_card_location": "Consultó la dirección en Georef. Revisá los resultados en Despacho.",
    "list_units": "Consultó qué unidades están libres.",
    "propose_plan": "Preparó una propuesta. Revisá el plan de abajo antes de aprobarlo.",
}

COPILOT_RECOVERY = {
    "service_unavailable": "No pudimos consultar el mapa. Si la dirección de la carta está bien, podés confirmarla en Despacho.",
    "location_unconfirmed": "Para proponer una unidad, primero confirmá la ubicación en Despacho.",
    "unit_unavailable": "La unidad no está disponible. Revisá la flota en Despacho.",
}


def open_dispatch(sid):
    st.session_state.dispatch_focus = sid
    navigate("Despacho simulado")


def copilot_panel(sid, state, *, has_location, confirmed):
    with st.container(border=True, key=f"copilot-{sid}"):
        st.subheader(":material/assistant: Copiloto")
        if not has_location:
            st.caption("Primero necesitás saber dónde ocurrió el incidente.")
        elif confirmed:
            st.caption("El copiloto consulta qué unidades ficticias están libres y prepara una propuesta para tu aprobación.")
        else:
            st.caption("Buscá la dirección en el mapa o confirmala si ya está bien. Con la dirección confirmada, el copiloto puede proponer una unidad.")
        action = "Proponer unidad con el copiloto" if confirmed else "Buscar en el mapa con el copiloto"
        if st.button(action, type="primary", icon=":material/arrow_forward:",
                     key=f"run-copilot-{sid}-{state['version']}", disabled=not has_location):
            with st.spinner("El copiloto está revisando el incidente…"):
                api("POST", f"/sessions/{sid}/copilot", json={"version": state["version"]})
            st.rerun()

        rounds = [i for i, event in enumerate(state["trace"]) if event["action"] == "copilot"]
        if not rounds:
            return
        start = rounds[-2] + 1 if len(rounds) > 1 else 0
        recent = [event for event in state["trace"][start:rounds[-1]]
                  if event["role"] == "copilot" and event["action"] != "copilot_step"]
        if not recent:
            st.info("Esta revisión terminó sin acciones. Podés seguir entrevistando al testigo.")
            return
        st.markdown("**Última revisión**")
        for event in recent:
            if event["status"] == "ok":
                message = COPILOT_MESSAGES.get(event["action"])
                if message:
                    st.write(message)
                continue
            reason = (event["detail"] or "").split(" ", 1)[0]
            st.warning(COPILOT_RECOVERY.get(reason, "El copiloto no pudo completar una acción. "
                                          "Podés continuar con el registro y revisar el detalle técnico."))


def ask_testigo(sid, state):
    with st.container(border=True, key="question_composer"):
        st.subheader("Tu próxima pregunta", anchor="tu-proxima-pregunta")
        channel = st.radio("Entrada del operador", ["Texto", "Micrófono"], horizontal=True)
        if channel == "Micrófono":
            voice_turn(sid, state)
        else:
            draft_key = f"question-{sid}-{state['version']}"
            suggestion = (state["question"] or "").strip()
            if suggestion:
                st.markdown("**Sugerencia**")
                st.write(suggestion)
                if suggestion.startswith("¿") or suggestion.endswith("?"):
                    st.button("Usar pregunta sugerida", icon=":material/arrow_downward:",
                              on_click=st.session_state.__setitem__, args=(draft_key, suggestion))
            with st.form(f"ask-{sid}-{state['version']}", border=False):
                question = st.text_input("Preguntale al testigo", key=draft_key, max_chars=1000,
                                         placeholder="Escribí o editá tu pregunta")
                submit = st.form_submit_button("Preguntar", type="primary")
            if submit and question.strip():
                api("POST", f"/sessions/{sid}/turns",
                    json={"version": state["version"], "text": question.strip()})
                st.rerun()
        st.link_button("Abrir llamada por voz",
                       f"{PUBLIC_API}/voice#ws={quote(st.session_state.workspace)}&sid={quote(sid)}",
                       icon=":material/mic:")


def play_local_voice(text, mic_enabled):
    # Speech goes to the browser's own local voice. Escape the transcript as text, never script.
    st.iframe("""<!doctype html><meta charset="utf-8">
    <button id="play">Escuchar testigo</button> <button id="stop">Interrumpir</button>
    <button id="barge" """ + ("" if mic_enabled else "hidden") + """>Interrumpir y grabar</button>
    <output id="status" aria-live="polite"></output><div id="line" hidden>""" + escape(text) + """</div>
    <script>
    const status = document.getElementById("status");
    let generation = 0;
    function interrupt(message) {
      generation += 1;
      window.speechSynthesis?.cancel();
      status.textContent = message;
    }
    function recordButton() {
      return window.parent.document.querySelector('[data-testid="stAudioInput"] button[aria-label="Record"]');
    }
    function onRecord(event) {
      const record = recordButton();
      if (record && record.contains(event.target)) {
        interrupt("Reproducción detenida · grabando");
      }
    }
    const parentDocument = window.parent.document;
    parentDocument.addEventListener("click", onRecord, true);
    document.getElementById("barge").onclick = () => {
      interrupt("Reproducción detenida");
      const record = recordButton();
      if (record && !record.disabled) {
        record.click();
      } else {
        status.textContent = "Micrófono no disponible";
      }
    };
    document.getElementById("play").onclick = () => {
      if (parentDocument.querySelector('[data-testid="stAudioInput"] button[aria-label="Stop recording"]')) {
        status.textContent = "Detené la grabación antes de reproducir";
        return;
      }
      if (!("speechSynthesis" in window)) { status.textContent = "Voz no disponible"; return; }
      const synth = window.speechSynthesis;
      const voice = synth.getVoices().find(v => v.localService && v.lang.toLowerCase().startsWith("es"));
      if (!voice) { status.textContent = "No hay voz local en castellano"; return; }
      interrupt("");
      const current = generation;
      const answer = new SpeechSynthesisUtterance(document.getElementById("line").textContent);
      answer.voice = voice;
      answer.lang = voice.lang;
      const start = performance.now();
      answer.onstart = () => {
        if (current === generation) status.textContent = "Inicio de voz: " + Math.round(performance.now() - start) + " ms";
      };
      answer.onerror = event => {
        if (current === generation && !["canceled", "interrupted"].includes(event.error)) {
          status.textContent = "No se pudo reproducir la voz";
        }
      };
      synth.speak(answer);
    };
    document.getElementById("stop").onclick = () => interrupt("Reproducción detenida");
    window.addEventListener("pagehide", () => {
      parentDocument.removeEventListener("click", onRecord, true);
      window.speechSynthesis?.cancel();
    });
    </script>""", height=55, alt="Reproductor de voz del testigo")


def voice_turn(sid, state):
    last_response = next((turn["text"] for turn in reversed(state["turns"]) if turn["role"] == "caller"), "")
    enabled = api("GET", "/audio/capabilities")["enabled"]
    if last_response:
        play_local_voice(last_response, enabled and len(state["turns"]) < 59)
    if not enabled:
        st.info("El micrófono requiere configurar STT local según el README.")
        return
    if len(state["turns"]) >= 59:
        st.info("La sesión alcanzó el límite de turnos.")
        return
    scope = (sid, state["version"])
    recording = st.audio_input("Grabar pregunta", key=f"voice-{sid}-{state['version']}")
    if st.button("Transcribir pregunta", disabled=recording is None):
        started = perf_counter()
        with st.spinner("Transcribiendo la pregunta…"):
            segments = api("POST", "/audio/transcribe", params={"language":"es"}, content=recording.getvalue())
        st.session_state.voice_draft = (scope, " ".join(seg["text"] for seg in segments),
                                        perf_counter() - started)
    draft = st.session_state.get("voice_draft")
    if draft and draft[0] == scope:
        st.caption(f"Transcripción · {draft[2]:.1f} s")
        with st.form(f"voice-draft-{sid}-{state['version']}"):
            question = st.text_area("Revisar pregunta", draft[1][:1000], max_chars=1000)
            submitted = st.form_submit_button("Enviar pregunta al testigo")
        if submitted and question.strip():
            api("POST", f"/sessions/{sid}/turns", json={"version":state["version"],"text":question})
            st.session_state.pop("voice_draft", None)
            st.rerun()


def select_scenario(names, key, label="Escenario"):
    return st.selectbox(label, names, format_func=names.get, key=key)


def navigate(page):
    st.session_state.page = page


def navigation(page):
    st.html("""
    <style>
    [data-testid="stAppDeployButton"] {display: none;}
    .stMainBlockContainer {max-width: 72rem; padding-top: 2.2rem;}
    .st-key-simulation_setup {max-width: 47rem; margin-inline: auto;}
    .st-key-usage_guide {max-width: 56rem; margin-inline: auto;}
    .st-key-usage_guide img {border: 1px solid rgba(127,127,127,.28); border-radius: 8px;}
    .st-key-home_call [data-testid="stVerticalBlockBorderWrapper"] {border-color: #0f766e;}
    .st-key-primary_nav {padding-block: .35rem; border-block: 1px solid rgba(127,127,127,.24);}
    .st-key-primary_nav button {justify-content: center; min-height: 2.65rem;}
    .st-key-primary_nav button[kind="primary"] {color: #087b70; background: rgba(13,148,136,.12); border-color: transparent;}
    .st-key-primary_nav button[kind="primary"]:hover {background: rgba(13,148,136,.20);}
    .st-key-home_call button[kind="primary"], .st-key-simulation_setup button[kind="primary"],
    .st-key-question_composer button[kind="primaryFormSubmit"],
    [class*="st-key-copilot-"] button[kind="primary"] {
        background: #08766c; border-color: #08766c; color: #fff;
    }
    .st-key-home_call button[kind="primary"]:hover, .st-key-simulation_setup button[kind="primary"]:hover {
        background: #065c54; border-color: #065c54;
    }
    @media (max-width: 640px) {
        .st-key-primary_nav [data-testid="stHorizontalBlock"] {gap: .15rem; flex-wrap: nowrap;}
        .st-key-primary_nav [data-testid="stColumn"] {min-width: 0 !important;}
        .st-key-primary_nav button {padding-inline: .1rem;}
        .st-key-primary_nav button p {font-size: .75rem;}
    }
    </style>
    """)
    st.title("Emergency Call Harness")
    st.caption("Simulación educativa de llamadas de emergencia")
    targets = {"Inicio": "Inicio", "Incidentes": "Incidentes",
               "Despacho simulado": "Despacho", "Laboratorio": "Laboratorio", "Cómo usar": "Cómo usar"}
    active = "Inicio" if page in {"Nueva simulación", "Llamada", "Audio grabado"} else page
    with st.container(key="primary_nav"):
        for column, (target, label) in zip(st.columns(len(targets)), targets.items()):
            column.button(label, type="primary" if active == target else "tertiary", width="stretch",
                          key=f"nav_{target}", on_click=navigate, args=(target,))


def home():
    st.header("Centro de operaciones")
    st.caption("Elegí cómo querés empezar el ejercicio.")
    call, audio = st.columns([1.2, 1])
    with call.container(border=True, height="stretch", key="home_call"):
        st.subheader(":material/phone_in_talk: Simular una llamada")
        st.write("Entrevistá a un testigo ficticio y seguí cómo se completa la Carta de Llamada.")
        st.button("Simular una llamada", type="primary", width="stretch",
                  on_click=navigate, args=("Nueva simulación",))
        if st.session_state.get("sid"):
            st.button("Retomar la última simulación", width="stretch",
                      help="Abre la simulación guardada y te permite continuar la entrevista.",
                      on_click=navigate, args=("Llamada",))
    with audio.container(border=True, height="stretch"):
        st.subheader(":material/graphic_eq: Analizar un audio")
        st.write("Cargá una grabación para transcribirla, escuchar los segmentos y revisar los datos extraídos.")
        st.button("Cargar audio", width="stretch", on_click=navigate, args=("Audio grabado",))
    incidents, dispatch = st.columns([1.2, 1])
    with incidents.container(border=True, height="stretch"):
        st.subheader(":material/assignment: Registro de incidentes")
        st.write("Consultá las llamadas guardadas, sus evidencias y el historial de cambios.")
        st.button("Ver incidentes", type="tertiary", icon=":material/arrow_forward:",
                  on_click=navigate, args=("Incidentes",))
    with dispatch.container(border=True, height="stretch"):
        st.subheader(":material/local_shipping: Despacho simulado")
        st.write("Confirmá ubicaciones y revisá propuestas para la flota ficticia.")
        st.button("Ver despachos", type="tertiary", icon=":material/arrow_forward:",
                  on_click=navigate, args=("Despacho simulado",))
    with st.container(border=True):
        st.subheader(":material/science: Laboratorio de evaluación")
        st.write("Reproducí escenarios y compará cómo actúa el harness ante errores.")
        st.button("Abrir laboratorio", type="tertiary", icon=":material/arrow_forward:",
                  on_click=navigate, args=("Laboratorio",))


def simulation_setup(names):
    with st.container(key="simulation_setup"):
        st.button("Volver al inicio", icon=":material/arrow_back:", type="tertiary",
                  on_click=navigate, args=("Inicio",))
        st.header("Nueva simulación")
        st.caption("Elegí el escenario. Después vas a poder entrevistar al testigo.")
        featured = {
            "kiosco": "Separá la ubicación del testigo de la del incidente.",
            "desconocido": "Practicá cuando al testigo le falta información.",
            "altura": "Revisá qué pasa cuando el testigo corrige una dirección.",
        }
        options = {scenario: f"{names[scenario]} · {hint}" for scenario, hint in featured.items()
                   if scenario in names}
        if other := {scenario: title for scenario, title in names.items() if scenario not in options}:
            options["more"] = "Ver más escenarios"
        scenario = st.radio("Escenario de emergencia", options, format_func=options.get)
        if scenario == "more":
            scenario = select_scenario(other, "more_scenarios", label="Otros escenarios")
        with st.expander("Configuración avanzada"):
            modes = {"guarded": "Estructurales", "verified": "Estructurales + verificador"}
            providers = {"offline": "Reglas locales"}
            if os.getenv("ECH_ALLOW_REMOTE") == "1":
                providers["remote"] = "API de modelo"
            mode = st.selectbox("Controles del harness", modes, format_func=modes.get)
            provider = st.selectbox("Proveedor", providers, format_func=providers.get)
        if st.button("Iniciar simulación", type="primary", width="stretch", disabled=scenario is None):
            result = api("POST", "/sessions", json={"scenario": scenario, "mode": mode, "provider": provider})
            st.session_state.sid = result["id"]
            navigate("Llamada")
            st.rerun()


def registry_access():
    with st.expander("Acceso a mi registro"):
        st.caption("Guardá esta clave para recuperar tus llamadas después de cerrar el navegador.")
        st.code(st.session_state.workspace, language=None)
        with st.form("recover_workspace", clear_on_submit=True):
            recover = st.text_input("Clave de un registro anterior", type="password", max_chars=128)
            if st.form_submit_button("Recuperar registro"):
                if not (32 <= len(recover.strip()) <= 128) or not recover.isascii() or not all(c.isalnum() or c in "-_" for c in recover.strip()):
                    st.error("La clave debe tener entre 32 y 128 caracteres válidos.")
                else:
                    st.session_state.workspace = recover.strip()
                    for key in ("sid", "audio_id", "audio_file", "geo_result", "voice_draft", "report"):
                        st.session_state.pop(key, None)
                    st.rerun()


page = st.session_state.get("page", "Inicio")
navigation(page)

if page == "Inicio":
    home()
    st.stop()

if page == "Cómo usar":
    show_usage_guide()
    st.stop()

if page == "Audio grabado":
    st.header("Analizar un audio")
    enabled = api("GET", "/audio/capabilities")["enabled"]
    if not enabled:
        st.info("Configurá las herramientas de transcripción local según el README.")
    upload = st.file_uploader("Grabación de hasta dos minutos", type=["wav", "mp3", "m4a", "ogg", "flac"])
    languages = {"auto":"Automático", "es":"Castellano", "fr":"Francés", "en":"Inglés"}
    language = st.selectbox("Idioma sugerido", languages, format_func=languages.get)
    audio_providers = ["offline", "remote"] if os.getenv("ECH_ALLOW_REMOTE") == "1" else ["offline"]
    audio_provider = st.selectbox("Extractor", audio_providers, key="audio_provider",
                                  format_func=lambda p: "Reglas locales" if p == "offline" else "API de modelo")
    if st.button("Transcribir e iniciar revisión", disabled=not enabled or upload is None):
        if upload.size > 8 * 1024 * 1024:
            st.error("El audio excede 8 MiB.")
        else:
            data = upload.getvalue()
            with st.spinner("Transcribiendo en esta computadora…"):
                segments = api("POST", "/audio/transcribe", params={"language": language}, content=data)
                response = api("POST", "/audio/sessions", json={"segments": segments, "provider": audio_provider})
            st.session_state.audio_id = response["id"]
            st.session_state.audio_file = (data, upload.type)
    if "audio_id" not in st.session_state:
        st.stop()
    aid = st.session_state.audio_id
    state = api("GET", f"/sessions/{aid}")
    left, right = st.columns(2)
    with left:
        segments = {segment["id"]: segment for segment in state["audio_segments"]}
        chosen = st.selectbox("Segmento de la grabación", segments, format_func=lambda i:
            f"{i} · {segments[i]['start_ms']/1000:.1f} s · {segments[i]['text'][:55]}")
        segment = segments[chosen]
        data, audio_type = st.session_state.audio_file
        st.audio(data, format=audio_type or "audio/wav", start_time=segment["start_ms"] // 1000)
        roles = {"unknown":"Sin identificar", "caller":"Testigo", "operator":"Operador"}
        with st.form(f"segment-{aid}-{chosen}-{state['version']}"):
            role = st.radio("Quién habla", list(roles), index=list(roles).index(segment["speaker"]),
                            format_func=roles.get, horizontal=True)
            content = st.text_area("Texto del segmento", segment["text"], max_chars=1400)
            if st.form_submit_button("Guardar revisión del segmento") and content.strip():
                api("POST", f"/audio/sessions/{aid}/segments/{chosen}",
                    json={"speaker":role, "text":content, "version":state["version"]})
                st.rerun()
    with right:
        st.subheader("Carta de Llamada")
        st.caption("La extracción usa segmentos identificados como testigo.")
        show_skill(aid, state)
        show_card(state)
        edit_card(aid, state)
    st.stop()

if page == "Despacho simulado":
    st.header("Despacho simulado")
    st.caption("La flota es ficticia. Las asignaciones forman parte del ejercicio local.")
    sessions = api("GET", "/sessions")
    if not sessions:
        st.info("Iniciá una simulación o importá un audio para practicar.")
        st.stop()
    incident_ids = [item["id"] for item in sessions]
    focus = st.session_state.pop("dispatch_focus", None)
    if focus in incident_ids:
        st.session_state.dispatch_incident = focus
    elif st.session_state.get("dispatch_incident") not in incident_ids:
        active = st.session_state.get("sid")
        st.session_state.dispatch_incident = active if active in incident_ids else incident_ids[0]
    sid = st.selectbox("Incidente", incident_ids, index=None, key="dispatch_incident",
                       format_func=lambda value: value[:8])
    state = api("GET", f"/sessions/{sid}")
    result = api("GET", f"/cad/{sid}")
    left, right = st.columns(2)
    with left:
        st.subheader("Ubicación del incidente")
        entry = state["card"].get("incident_place") or {}
        st.text(entry.get("value") or "Pendiente")
        confirmed = bool(entry.get("value") and entry.get("source") == "operator")
        if confirmed:
            st.success("Dirección confirmada para el despacho.")
        elif entry.get("value"):
            st.caption("Si la dirección es correcta, confirmala para poder asignar una unidad.")
            if st.button("Confirmar esta dirección", type="primary", icon=":material/check:"):
                api("POST", f"/sessions/{sid}/corrections",
                    json={"version": state["version"], "field": "incident_place", "value": entry["value"]})
                st.rerun()
        else:
            st.caption("Preguntale al testigo dónde ocurrió o ingresá una dirección de prueba.")
        places = api("GET", "/cad/places")
        source = st.radio("Consulta", ["card", "test"], horizontal=True, format_func=lambda v: {
            "card": "Ubicación de la carta", "test": "Dirección pública de prueba"}[v])
        place = None
        if source == "test":
            place = st.selectbox("Dirección pública de prueba", places,
                                 format_func=lambda p: places[p]["query"]["direccion"] + (
                                     f" · {places[p]['query'].get('provincia', '').title()}" if places[p]["query"].get("provincia") else ""))
        st.caption("Sólo se envían a Georef direcciones de la lista de prueba, nunca el texto de la llamada.")
        key = (sid, state["version"], source, place)
        if st.button("Buscar en Georef", disabled=source == "card" and not entry.get("value")):
            body = {"version": state["version"]}
            if place:
                body["place"] = place
            query = api("POST", f"/cad/{sid}/georef", json=body, warn_status=(422, 502))
            if query is not None:
                st.session_state.geo_result = (key, query)
        saved = st.session_state.get("geo_result")
        if (not saved or saved[0] != key) and result.get("georef"):
            saved = (key, {**result["georef"], "status": "ambiguous" if len(result["georef"]["candidates"]) != 1 else "single",
                           "reasons": []})
            st.caption("Consulta hecha por el copiloto para esta versión de la carta.")
        if saved and saved[0] == key:
            query = saved[1]
            candidates = query["candidates"]
            reasons = {"sin_candidatos": "sin candidatos", "nombre_distinto": "ningún candidato tiene el mismo nombre de calle",
                       "varios_lugares": "la dirección existe en varios lugares", "nombres_parecidos": "hay calles con nombres parecidos",
                       "sin_localidad": "la consulta no indica localidad"}
            label = {"none": "Sin resultados", "single": "Un candidato", "ambiguous": "Resultado ambiguo"}[query["status"]]
            st.caption(f"{label} · " + ", ".join(reasons[r] for r in query["reasons"]) if query["reasons"] else label)
            if not candidates:
                st.info("Georef no devolvió candidatos. Confirmá la ubicación manualmente.")
            else:
                index = st.selectbox("Candidato de Georef", range(len(candidates)),
                                     format_func=lambda i: candidates[i]["label"] + ("" if candidates[i]["street_match"] else " · otro nombre de calle"))
                candidate = candidates[index]
                if candidate["latitude"] is not None and candidate["longitude"] is not None:
                    st.caption(f"{candidate['latitude']:.5f}, {candidate['longitude']:.5f}")
                else:
                    st.caption("Sin coordenadas: la distancia de las unidades no se calcula.")
                if st.button("Confirmar candidato"):
                    api("POST", f"/cad/{sid}/location",
                        json={"version":state["version"],"query_id":query["id"],"index":index})
                    st.rerun()
        with st.expander("Editar la dirección o revisar la carta"):
            show_card(state)
            edit_card(sid, state)
    with right:
        st.subheader("Flota del ejercicio")
        labels_status = {"libre": "Libre", "asignada": "Asignada", "fuera_de_servicio": "Fuera de servicio"}
        st.table([{"Unidad": unit["id"], "Tipo": unit["kind"], "Base": unit["base"],
                   "Estado": labels_status[unit["status"]],
                   "Distancia": f"{unit['distance_km']:.1f} km" if unit["distance_km"] is not None else "—"}
                  for unit in result["fleet"]])
        kind = st.selectbox("Tipo de unidad ficticia", ["ambulancia", "bomberos", "patrulla"])
        if st.button("Proponer asignación", disabled=not confirmed):
            api("POST", f"/cad/{sid}/plans", json={"version":state["version"],"kind":kind})
            st.rerun()
        st.subheader("Planes")
        copilot_panel(sid, state, has_location=bool(entry.get("value")), confirmed=confirmed)
        labels = {"proposed":"Propuesto", "approved":"Aprobado", "released":"Liberado", "rejected":"Rechazado"}
        actions = {"proposed":[("approve", "Aprobar asignación"), ("reject", "Rechazar")],
                   "approved":[("release", "Liberar recurso")]}
        for plan in result["plans"]:
            author = "copiloto" if plan.get("proposer") == "copilot" else "operador"
            st.text(f"{plan['unit']} · {labels[plan['status']]} · {plan['location']} · propuesto por {author}")
            if plan.get("justification"):
                st.caption(plan["justification"])
            for action, label in actions.get(plan["status"], []):
                stale = action == "approve" and plan.get("card_version") != state["card_version"]
                if st.button(label, key=f"{plan['id']}-{action}", disabled=stale):
                    api("POST", f"/cad/{sid}/plans/{plan['id']}", json={"action":action})
                    st.rerun()
    st.stop()

if page == "Laboratorio":
    st.header("Laboratorio de evaluación")
    names = {s["id"]: s["title"] for s in api("GET", "/scenarios")}
    scenario = select_scenario(names, "evaluation_scenario")
    st.caption("Diálogo fijo · Extractor y verificador locales por reglas")
    if st.button("Reproducir escenario"):
        st.session_state.report = api("GET", "/lab/" + quote(scenario))
    report = st.session_state.get("report")
    if report and report["scenarios"] == [scenario]:
        labels = {"direct":"Directa", "guarded":"Con controles", "verified":"Con verificador"}
        st.table([{"Configuración": labels[k], "Aciertos": v["matches"], "Campos evaluados": v["checks"],
                   "Omisiones": v["omissions"], "Valores distintos": v["wrong_nonempty"],
                   "Mayor duración del error (turnos)": v["longest_error_turns"]} for k, v in report["metrics"].items()])
        mode = st.selectbox("Configuración que querés inspeccionar", labels, format_func=labels.get)
        rows = [row for row in report["details"] if row["mode"] == mode]
        first = next((row for row in rows if row["differences"]), None)
        if first:
            st.warning(f"La primera diferencia aparece en la intervención {first['turn']} del testigo.")
        else:
            st.success("Los estados coinciden con las expectativas de este escenario.")
        number = st.slider("Intervención del testigo", 1, len(rows), 1, key="step_"+scenario)
        row = rows[number-1]
        if row.get("question"):
            st.text("Operador · " + row["question"])
        st.text("Testigo · " + row.get("caller", ""))
        st.table([{"Campo": label, "Esperado": row.get("expected", {}).get(field) or "Pendiente",
                   "Registrado": (row.get("card", {}).get(field) or {}).get("value") or "Pendiente"}
                  for field, label in LABELS.items()])
        with st.expander("Inspeccionar operaciones de esta intervención"):
            st.json(row["trace"])
        st.write("Inyección de fallos")
        st.table([{"Caso": item["case"], "Motivo": item["reason"], "Carta protegida": item["passed"]}
                  for item in report["fault_checks"]])
    st.stop()

if page == "Incidentes":
    st.header("Registro de incidentes")
    registry_access()
    sessions = api("GET", "/sessions")
    if not sessions:
        st.info("Tu sesión de navegador aún no tiene llamadas guardadas.")
        st.stop()
    by_id = {s["id"]: s for s in sessions}
    sid = st.selectbox("Llamada", by_id, format_func=lambda i: f"{by_id[i]['updated']} · {i[:8]}")
    revision = st.number_input("Versión", 1, by_id[sid]["version"], by_id[sid]["version"], key="rev_"+sid)
    state = api("GET", f"/sessions/{sid}", params={"revision": revision})
    left, right = st.columns(2)
    with left:
        st.subheader("Conversación")
        show_turns(state)
    with right:
        st.subheader("Carta guardada")
        show_card(state)
    st.json(state["trace"], expanded=False)
    st.stop()

names = {s["id"]: s["title"] for s in api("GET", "/scenarios")}
sid = st.session_state.get("sid")
if page == "Nueva simulación" or not sid:
    simulation_setup(names)
    st.stop()

state = api("GET", "/sessions/" + sid)
st.button("Nueva simulación", icon=":material/add:", type="tertiary",
          on_click=navigate, args=("Nueva simulación",))
st.subheader(names[state["scenario"]])
st.caption(f"Versión {state['version']} · {state['provider']} · {state['mode']}")
left, right = st.columns([1.15, 1])
with left:
    st.subheader("Conversación")
    with st.container(height=260, autoscroll=True, key="call_transcript"):
        show_turns(state)
    ask_testigo(sid, state)
with right:
    st.subheader("Carta de Llamada")
    show_card(state)
    edit_card(sid, state)
    triage_panel(sid, state)
st.button("Ir a Despacho", icon=":material/arrow_forward:", on_click=open_dispatch, args=(sid,))
with st.expander("Guía y reconexión"):
    show_skill(sid, state, show_question=False)
    if st.button("Simular corte y reconexión"):
        api("POST", f"/sessions/{sid}/reconnect", json={"version": state["version"]})
        st.rerun()
with st.expander("Inspeccionar traza de ejecución"):
    st.json(state["trace"])
