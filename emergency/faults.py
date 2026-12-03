from .agents import Agents
from .contracts import Entry, Proposal, Session, Turn
from .runtime import execute_proposal


def fault_checks():
    valid = Proposal(field="incident", value="choque", turn=1, quote="Vi un choque")
    cases = [
        ("Rol sin permisos", "caller", 2, valid, "permission"),
        ("Versión vencida", "extractor", 1, valid, "stale_version"),
        ("Turno inexistente", "extractor", 2, valid.model_copy(update={"turn": 9}), "unknown_turn"),
        ("Cita inventada", "extractor", 2, valid.model_copy(update={"quote": "texto inventado"}), "missing_evidence"),
        ("Corrección humana", "extractor", 2, valid, "human_review"),
        ("Ubicación mal atribuida", "extractor", 2, Proposal(field="incident_place", value="el kiosco", turn=1,
                                                         quote="Estoy en el kiosco"), "unsupported"),
    ]
    rows = []
    for label, role, version, proposal, expected in cases:
        session = Session(scenario="fixture", provider="offline", mode="verified", version=2,
                          turns=[Turn(role="caller", text="Vi un choque. Estoy en el kiosco.")])
        if expected == "human_review":
            session.card[proposal.field] = Entry(value=None, source="operator")
        before = session.model_copy(deep=True)
        reason = execute_proposal(session, proposal, Agents("offline", session.trace), "verified", role, version)
        rows.append({"case": label, "reason": reason, "passed": reason == expected and session.card == before.card})
    return rows
