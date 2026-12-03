import os
import secrets
from urllib.parse import quote

import httpx
import streamlit as st

from emergency.contracts import LABELS

st.set_page_config(page_title="Emergency Call Harness", layout="wide")
BASE = os.getenv("ECH_BACKEND", "http://127.0.0.1:8000").rstrip("/")
if "workspace" not in st.session_state:
    st.session_state.workspace = secrets.token_urlsafe(32)


def api(method, path, **kwargs):
    try:
        response = httpx.request(method, BASE + path, headers={"X-Workspace": st.session_state.workspace},
                                 timeout=600, **kwargs)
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
            st.caption(f"Turno {entry['turn']} · {entry['quote']}")


def show_turns(state):
    for i, turn in enumerate(state["turns"], 1):
        role = "Operador" if turn["role"] == "operator" else "Testigo"
        st.caption(f"{i} · {role}")
        st.text(turn["text"])


def select_scenario(key):
    return st.selectbox("Escenario", names, format_func=names.get, key=key)


st.title("Emergency Call Harness")
st.caption("Simulación educativa por texto · Casos ficticios")
names = {s["id"]: s["title"] for s in api("GET", "/scenarios")}
with st.sidebar.expander("Acceso a mi registro"):
    st.caption("Guardá esta clave para recuperar tus llamadas después de cerrar el navegador.")
    st.code(st.session_state.workspace, language=None)
    with st.form("recover_workspace", clear_on_submit=True):
        recover = st.text_input("Clave de un registro anterior", type="password", max_chars=128)
        if st.form_submit_button("Recuperar registro"):
            if not (32 <= len(recover.strip()) <= 128) or not recover.isascii() or not all(c.isalnum() or c in "-_" for c in recover.strip()):
                st.error("La clave debe tener entre 32 y 128 caracteres válidos.")
            else:
                st.session_state.workspace = recover.strip()
                st.session_state.pop("sid", None)
                st.rerun()
page = st.sidebar.radio("Espacio", ["Operaciones", "Registro de incidentes", "Laboratorio"])
if page == "Laboratorio":
    st.header("Laboratorio de evaluación")
    scenario = select_scenario("evaluation_scenario")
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

if page == "Registro de incidentes":
    st.header("Registro de incidentes")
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

with st.sidebar:
    scenario = select_scenario("ops_scenario")
    mode = st.selectbox("Controles", ["guarded", "verified"], format_func=lambda m: {
        "guarded": "Estructurales", "verified": "Estructurales + verificador"}[m])
    providers = ["offline", "remote"] if os.getenv("ECH_ALLOW_REMOTE") == "1" else ["offline"]
    provider = st.selectbox("Proveedor", providers, format_func=lambda p: "Reglas locales" if p == "offline" else "API de modelo")
    if st.button("Iniciar simulación", type="primary"):
        result = api("POST", "/sessions", json={"scenario": scenario, "mode": mode, "provider": provider})
        st.session_state.sid = result["id"]

sid = st.session_state.get("sid")
if not sid:
    st.info("Elegí un escenario e iniciá la simulación para entrevistar al testigo.")
    st.stop()
state = api("GET", "/sessions/" + sid)
st.subheader(names[state["scenario"]])
st.caption(f"Versión {state['version']} · {state['provider']} · {state['mode']}")
left, right = st.columns([1.15, 1])
with left:
    st.subheader("Conversación")
    show_turns(state)
    if state["question"]:
        st.caption("Pregunta sugerida · " + state["question"])
    with st.form("ask_"+sid+"_"+str(state["version"])):
        question = st.text_input("Preguntale al testigo", max_chars=1000)
        submit = st.form_submit_button("Preguntar")
    if submit and question.strip():
        api("POST", f"/sessions/{sid}/turns", json={"version": state["version"], "text": question})
        st.rerun()
with right:
    st.subheader("Carta de Llamada")
    show_card(state)
    with st.expander("Confirmar o corregir un dato"):
        field = st.selectbox("Campo", list(LABELS), format_func=LABELS.get)
        entry = state["card"].get(field) or {}
        with st.form("edit_"+sid+"_"+field+"_"+str(state["version"])):
            value = st.text_input("Valor revisado (vacío si es desconocido)", entry.get("value") or "", max_chars=250)
            if st.form_submit_button("Guardar revisión humana"):
                api("POST", f"/sessions/{sid}/corrections", json={"version": state["version"], "field": field, "value": value})
                st.rerun()
with st.expander("Inspeccionar traza de ejecución"):
    st.json(state["trace"])
