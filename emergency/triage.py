"""START recommendation adapted to what a witness can report by phone.

The project accepted START after the teacher's answer: the system recommends a category to the
operator and never decides for them. Only three signs are used, because a witness cannot count
breaths or check a pulse: whether the person walks, breathes and responds when spoken to.

- Signs come from a typed observation with the turn and a literal quote of the witness. The
  harness checks the role, the turn, the quote and that the operator did not already set the sign.
- The recommendation is computed by code from the accepted signs. It is never stored as a fact.
- Only the operator stores a category (confirming or changing the recommendation).
- The witness may correct a sign after a recommendation exists. The harness records the change,
  recomputes the recommendation and, if the operator had already chosen a category, keeps that
  category and flags it for review until the operator chooses again.

Black (expectant) is not recommended: START assigns it after repositioning the airway on site,
which a phone call cannot verify. A witness reporting that the person does not breathe yields red.
"""

import re
import unicodedata
from typing import Literal

from pydantic import Field

from .contracts import SIGN_LABELS, Entry, FieldName, Model, Session, Sign, Trace, Turn

SOURCE = "https://chemm.hhs.gov/startadult.htm"
VERSION = "start-telefono-es-v1"
CATEGORIES = ("verde", "amarillo", "rojo")
CATEGORY_LABELS = {"verde": "Verde · puede esperar", "amarillo": "Amarillo · diferible", "rojo": "Rojo · inmediato"}
QUESTIONS = {
    Sign.walks: "¿La persona afectada puede caminar?",
    Sign.breathes: "¿La persona afectada respira?",
    Sign.responds: "¿La persona afectada te responde cuando le hablás?",
}
PERMISSIONS = {"triage": {"observe"}, "operator": {"observe", "confirm"}}
NEGATIVE_PEOPLE = re.compile(r"\b(no hay|ning[uú]n|nadie|sin (heridos|afectados|personas))\b")


class Observation(Model):
    sign: Sign
    value: Literal["si", "no"]
    turn: int = Field(ge=1)
    quote: str = Field(min_length=1, max_length=1400)


class Observations(Model):
    observations: list[Observation] = Field(max_length=3)


def plain(text):
    folded = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in folded if not unicodedata.combining(c))


PATTERNS = {
    Sign.walks: re.compile(r"\b(no\s+|ni\s+)?(?:puede|pueden|logra|esta|anda)\s+(?:caminar|caminando)\b"
                           r"|\b(no\s+|ni\s+)?camina\b"),
    Sign.breathes: re.compile(r"\b(no\s+|ni\s+)?respira\b"),
    Sign.responds: re.compile(r"\b(no\s+|ni\s+)?(?:me\s+|nos\s+|le\s+|te\s+)?(?:responde|contesta)\b"),
}
# Checked before removing accents, so that "no se mueve" is not read as "no sé".
UNSURE = re.compile(r"\bno\s+sé\b|\bno se si\b|\bno\s+(alcanzo|puedo (ver|saber)|estoy segur[oa])\b")


def offline_observe(turns: list[Turn]) -> list[Observation]:
    """Rule-based reading of the latest witness turn. Uncertain sentences are skipped."""
    index = len(turns)
    found = []
    for sentence in filter(None, (s.strip() for s in re.split(r"[.!?]", turns[-1].text))):
        if UNSURE.search(sentence.casefold()):
            continue
        text = plain(sentence)
        for sign, pattern in PATTERNS.items():
            match = pattern.search(text)
            if match:
                negated = any(group for group in match.groups())
                found.append(Observation(sign=sign, value="no" if negated else "si", turn=index, quote=sentence))
    return found


def involved(session: Session) -> bool:
    """START applies once the card reports someone affected."""
    entry = session.card.get(FieldName.people_affected)
    return bool(entry and entry.value and not NEGATIVE_PEOPLE.search(plain(entry.value)))


def recommend(session: Session) -> dict:
    """Recommended category from accepted signs, the reasons, and the next sign to ask about."""
    signs = {sign: entry.value for sign, entry in session.triage_signs.items()}
    reasons = [f"{SIGN_LABELS[sign]}: {value}" for sign, value in signs.items()]

    def result(category, missing=None):
        return {"category": category, "reasons": reasons, "missing": missing,
                "question": QUESTIONS[missing] if missing else None, "version": VERSION, "source": SOURCE}

    walks = signs.get(Sign.walks)
    if walks is None:
        return result(None, Sign.walks)
    if walks == "si":
        return result("verde")
    breathes = signs.get(Sign.breathes)
    if breathes is None:
        return result(None, Sign.breathes)
    if breathes == "no":
        return result("rojo")
    responds = signs.get(Sign.responds)
    if responds is None:
        return result(None, Sign.responds)
    return result("amarillo" if responds == "si" else "rojo")


def changes_since_choice(session: Session) -> list[str]:
    """Sign changes recorded after the operator's latest category (all of them if there is none)."""
    since = 0
    for position, event in enumerate(session.trace):
        if event.action == "triage_confirm" and event.status == "accepted":
            since = position + 1
    return [event.detail for event in session.trace[since:] if event.action == "triage_change"]


def needs_review(session: Session) -> bool:
    """The operator chose a category and the witness changed a sign afterwards."""
    return session.triage_category is not None and bool(changes_since_choice(session))


def pending(session: Session) -> bool:
    """Entry condition of the START skill node: a sign is missing, or a choice must be reviewed."""
    if not involved(session):
        return False
    if needs_review(session):
        return True
    return session.triage_category is None and recommend(session)["missing"] is not None


def guidance(session: Session) -> str:
    """Text of the START node: the next question for the witness, or a review for the operator."""
    if needs_review(session):
        chosen = session.triage_category.value
        current = recommend(session)["category"] or "sin determinar"
        return (f"El testigo cambió un dato de START después de que elegiste «{chosen}». "
                f"La recomendación ahora es «{current}». Revisá la categoría.")
    return recommend(session)["question"] or ""


def reject_reason(session: Session, observation: Observation, role: str):
    if "observe" not in PERMISSIONS.get(role, set()):
        return "permission"
    if observation.turn > len(session.turns):
        return "unknown_turn"
    turn = session.turns[observation.turn - 1]
    if turn.role != "caller" or observation.quote not in turn.text:
        return "missing_evidence"
    current = session.triage_signs.get(observation.sign)
    if current and current.source == "operator" and role != "operator":
        return "human_review"
    if current and current.turn and observation.turn < current.turn:
        return "older_turn"  # a re-read of the dialogue must not undo a later correction
    return None


def apply(session: Session, observations: list[Observation], role: str = "triage"):
    for observation in observations:
        current = session.triage_signs.get(observation.sign)
        if current and current.value == observation.value and current.source != "operator":
            continue  # nothing new: a model may repeat what it already reported
        reason = reject_reason(session, observation, role)
        if not reason and current:
            session.trace.append(Trace(role="runtime", action="triage_change", status="ok",
                                       detail=f"{observation.sign.value}: {current.value} -> {observation.value} "
                                              f"(turno {current.turn} -> {observation.turn})"))
        if not reason:
            session.triage_signs[observation.sign] = Entry(
                value=observation.value, source="operator" if role == "operator" else "extractor",
                turn=observation.turn, quote=observation.quote)
        session.trace.append(Trace(role=role, action="triage_observe", status="rejected" if reason else "accepted",
                                   detail=f"{observation.sign.value}={observation.value} {reason or ''}".strip()))


def observe(session: Session, agents):
    """Read the new turn for START signs while someone is affected, so corrections are caught."""
    if not involved(session):
        return
    if agents.provider == "offline":
        found = offline_observe(session.turns)
    else:
        found = agents.call(
            "triage", "Leé el diálogo de un ejercicio ficticio y registrá sólo lo que el testigo afirma sobre la "
            "persona afectada: si camina, si respira y si responde cuando le hablan. Usá valores si o no, el número "
            "del turno desde 1 y la frase literal. Si el testigo duda o no lo sabe, no registres nada.",
            [t.model_dump() for t in session.turns], Observations).observations
    apply(session, found)
    session.trace.append(Trace(role="runtime", action="triage_recommend", status="ok",
                               detail=recommend(session)["category"] or "sin_determinar"))


def confirm(session: Session, category: str, role: str):
    """Store the operator's category. The recommendation is recorded next to it."""
    if "confirm" not in PERMISSIONS.get(role, set()):
        session.trace.append(Trace(role=role, action="triage_confirm", status="rejected", detail="permission"))
        return "permission"
    if category not in CATEGORIES:
        session.trace.append(Trace(role=role, action="triage_confirm", status="rejected", detail="invalid_category"))
        return "invalid_category"
    suggested = recommend(session)["category"] or "sin_determinar"
    session.triage_category = Entry(value=category, source="operator")
    session.trace.append(Trace(role=role, action="triage_confirm", status="accepted",
                               detail=f"recomendada={suggested} elegida={category}"))
    return None
