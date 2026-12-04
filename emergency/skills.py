"""Educational intake guidance selected from a versioned tree."""

from dataclasses import dataclass

from pydantic import Field

from .contracts import FieldName, Model, Session, Trace


class Draft(Model):
    text: str = Field(min_length=1, max_length=400)

SOURCE = "https://cdn.ymaws.com/www.nena.org/resource/resmgr/standards/standards1/NENA-STA-020.2-2026_911CallP.pdf"
VERSION = "nena-intake-es-v1"


@dataclass(frozen=True)
class Skill:
    title: str
    section: str
    guidance: str


INTAKE = {
    "incident": Skill("Identificar el incidente", "5.2",
                      "¿Qué pasó en el lugar del incidente?"),
    "location": Skill("Aclarar la ubicación", "5.2 y 5.7.1",
                      "¿Dónde ocurrió el incidente? Podés indicar localidad, calle y altura o cruce."),
    "verify": Skill("Verificar la ubicación", "5.2.1",
                    "¿Podés repetir o confirmar el lugar donde ocurrió el incidente?"),
    "speaker": Skill("Revisar un segmento ambiguo", "5.2 y 5.5.5",
                     "Revisá el audio e identificá quién habla antes de incorporar ese dato."),
}


def use_next(session: Session, agents) -> str:
    incident = session.card.get(FieldName.incident)
    location = session.card.get(FieldName.incident_place)
    if session.audio_segments and any(seg.speaker == "unknown" for seg in session.audio_segments):
        selected = "speaker"
    elif not incident or not incident.value:
        selected = "incident"
    elif not location or not location.value:
        selected = "location"
    elif location.source != "operator":
        selected = "verify"
    else:
        session.trace.append(Trace(role="runtime", action="basic_suggestion", status="ok"))
        return agents.suggest(session.card)
    skill = INTAKE[selected]
    session.trace.append(Trace(role="runtime", action="load_skill", status="ok",
                               detail=f"{VERSION}/intake/{selected}"))
    if agents.provider == "offline" or selected == "speaker":
        return skill.guidance
    draft = agents.call("assistant", "Reformulá en una sola pregunta el paso de recepción indicado. "
                        "Limitate a la captura de información para un ejercicio ficticio.",
                        {"paso": skill.guidance}, Draft)
    return draft.text


def selected_skill(session: Session):
    event = next((event for event in reversed(session.trace) if event.action in {"load_skill", "basic_suggestion"}), None)
    if event is None or event.action != "load_skill":
        return None
    selected = event.detail.split("/")[-1]
    skill = INTAKE.get(selected)
    if skill is None:
        return None
    return {"id": selected, "title": skill.title, "section": skill.section, "source": SOURCE, "version": VERSION}
