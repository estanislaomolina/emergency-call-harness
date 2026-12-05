"""Educational intake guidance loaded node by node from a versioned tree.

The tree lives in data/skills/intake.json. Each node declares its source section, an entry
condition, the evidence it asks for and the nodes it may hand over to. The harness validates the
tree when it is loaded, records every node it loads and checks each transition against the tree.
"""

import json
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from . import triage
from .contracts import LABELS, FieldName, Model, Session, Trace


class Draft(Model):
    text: str = Field(min_length=1, max_length=400)


TREE_PATH = Path(__file__).parent / "data" / "skills" / "intake.json"
EXIT = "exit"
# Events that start a new step: entry conditions about "the latest turn" look after them.
STEP_MARKERS = {"turn", "audio_replay", "session_start"}


class Condition(Model):
    field_missing: FieldName | None = None
    field_unconfirmed: FieldName | None = None
    unknown_speaker: Literal[True] | None = None
    contradiction: Literal[True] | None = None
    reconnected: Literal[True] | None = None
    triage_pending: Literal[True] | None = None

    @model_validator(mode="after")
    def exactly_one(self):
        if sum(value is not None for value in self.model_dump().values()) != 1:
            raise ValueError("Cada condición de entrada debe declarar un único criterio.")
        return self


class Node(Model):
    id: str = Field(pattern=r"^[a-z_]+$")
    title: str
    section: str
    summary: str
    priority: int = Field(ge=1)
    source: str | None = None  # when the node follows a protocol other than the tree's source
    when: Condition
    requires: list[str]
    guidance: str = Field(min_length=1, max_length=400)
    transitions: list[str] = Field(min_length=1)


class Tree(Model):
    version: str
    source: str
    scope: str
    root: str
    nodes: list[Node] = Field(min_length=1)

    @model_validator(mode="after")
    def coherent(self):
        ids = [node.id for node in self.nodes]
        if len(set(ids)) != len(ids) or EXIT in ids:
            raise ValueError("IDs de nodo repetidos o reservados.")
        if len({node.priority for node in self.nodes}) != len(ids):
            raise ValueError("Las prioridades deben ser únicas.")
        if self.root not in ids:
            raise ValueError("La raíz no existe.")
        known = set(ids) | {EXIT}
        for node in self.nodes:
            unknown = set(node.transitions) - known
            if unknown:
                raise ValueError(f"Transición a nodos inexistentes desde {node.id}: {sorted(unknown)}")
            for item in node.requires:
                if item != "{field}" and item not in {field.value for field in FieldName}:
                    raise ValueError(f"Evidencia desconocida en {node.id}: {item}")
        graph = {node.id: node.transitions for node in self.nodes}
        reached, pending = set(), [self.root]
        while pending:
            current = pending.pop()
            if current in reached or current == EXIT:
                continue
            reached.add(current)
            pending.extend(graph[current])
        if reached != set(ids):
            raise ValueError(f"Nodos inalcanzables desde la raíz: {sorted(set(ids) - reached)}")
        for node in self.nodes:
            seen, pending = set(), [node.id]
            while pending:
                current = pending.pop()
                if current == EXIT:
                    break
                if current not in seen:
                    seen.add(current)
                    pending.extend(graph[current])
            else:
                raise ValueError(f"El nodo {node.id} no tiene salida.")
        return self


@lru_cache
def tree() -> Tree:
    return Tree.model_validate_json(TREE_PATH.read_text(encoding="utf-8"))


def nodes() -> dict[str, Node]:
    return {node.id: node for node in tree().nodes}


def index() -> list[dict]:
    """Compact view shown first: what each node is for, without its guidance."""
    return [{"id": node.id, "title": node.title, "summary": node.summary}
            for node in sorted(tree().nodes, key=lambda node: node.priority)]


def latest_step(trace: list[Trace]) -> list[Trace]:
    for position in range(len(trace) - 1, -1, -1):
        if trace[position].action in STEP_MARKERS:
            return trace[position + 1:]
    return list(trace)


def contradicted_field(session: Session) -> FieldName | None:
    events = [event for event in latest_step(session.trace) if event.action == "contradiction"]
    return events[-1].field if events else None


def holds(condition: Condition, session: Session) -> bool:
    if condition.field_missing:
        entry = session.card.get(condition.field_missing)
        return not entry or not entry.value
    if condition.field_unconfirmed:
        entry = session.card.get(condition.field_unconfirmed)
        return bool(entry and entry.value and entry.source != "operator")
    if condition.unknown_speaker:
        return any(segment.speaker == "unknown" for segment in session.audio_segments)
    if condition.contradiction:
        return contradicted_field(session) is not None
    if condition.reconnected:
        # Holds until the next turn: the callback has not yet been answered.
        marker = f"turns={len(session.turns)}"
        return any(event.action == "reconnect" and event.detail == marker for event in latest_step(session.trace))
    if condition.triage_pending:
        return triage.pending(session)
    return False


def previous_node(session: Session) -> str | None:
    for event in reversed(session.trace):
        if event.action == "load_skill" and event.status == "ok":
            return event.detail.split("/")[-1]
        if event.action == "basic_suggestion":
            return EXIT
    return None


def select(session: Session) -> Node | None:
    for node in sorted(tree().nodes, key=lambda node: node.priority):
        if holds(node.when, session):
            return node
    return None


def render(node: Node, session: Session) -> str:
    field = contradicted_field(session)
    label = LABELS.get(field, "") if field else ""
    return node.guidance.replace("{label}", label).replace("{pregunta}", triage.guidance(session))


def record_transition(session: Session, target: str):
    before = previous_node(session)
    if before is None or before == target:
        return
    allowed = before == EXIT or target in nodes()[before].transitions
    session.trace.append(Trace(role="runtime", action="skill_transition", status="ok" if allowed else "not_allowed",
                               detail=f"{before}->{target}"))


def load(session: Session, node_id: str) -> Node:
    """Authorize and record the load of one node. Only this node's guidance is exposed."""
    node = nodes()[node_id]
    record_transition(session, node.id)
    session.trace.append(Trace(role="runtime", action="load_skill", status="ok",
                               detail=f"{tree().version}/intake/{node.id}"))
    return node


def use_next(session: Session, agents) -> str:
    node = select(session)
    if node is None:
        record_transition(session, EXIT)
        session.trace.append(Trace(role="runtime", action="basic_suggestion", status="ok"))
        return agents.suggest(session.card)
    load(session, node.id)
    guidance = render(node, session)
    # Operator reviews (speaker, START choice to revisit) are shown as they are, not as a question.
    if agents.provider == "offline" or node.id == "speaker" or (node.id == "start" and triage.needs_review(session)):
        return guidance
    draft = agents.call("assistant", "Reformulá en una sola pregunta el paso de recepción indicado. "
                        "Limitate a la captura de información para un ejercicio ficticio.",
                        {"paso": guidance}, Draft)
    return draft.text


def selected_skill(session: Session):
    node_id = previous_node(session)
    if node_id in (None, EXIT):
        return None
    node = nodes().get(node_id)
    if node is None:
        return None
    path = [event.detail for event in session.trace if event.action == "skill_transition"]
    return {"id": node.id, "title": node.title, "section": node.section, "source": node.source or tree().source,
            "version": tree().version, "requires": node.requires, "transitions": node.transitions,
            "path": path[-10:]}
