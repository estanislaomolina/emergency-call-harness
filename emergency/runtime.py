from time import perf_counter

from .agents import Agents
from .contracts import Entry, Session, Trace, Turn

from . import triage
from .skills import use_next

PERMISSIONS = {"extractor": {"propose"}, "operator": {"correct"}, "verifier": set(), "caller": set(), "assistant": set()}


def reject_reason(session, proposal, role, version):
    if "propose" not in PERMISSIONS.get(role, set()):
        return "permission"
    if version != session.version:
        return "stale_version"
    if proposal.turn > len(session.turns):
        return "unknown_turn"
    turn = session.turns[proposal.turn - 1]
    if turn.role != "caller" or proposal.quote not in turn.text:
        return "missing_evidence"
    current = session.card.get(proposal.field)
    if current and current.source == "operator":
        return "human_review"
    return None


def execute_proposal(session, proposal, agents, mode, role, expected_version):
    reason = None
    if mode != "direct":
        reason = reject_reason(session, proposal, role, expected_version)
    if not reason and mode == "verified" and not agents.verify(session.turns, proposal):
        reason = "unsupported"
    if not reason:
        previous = session.card.get(proposal.field)
        if previous and previous.source == "extractor" and previous.value and previous.turn != proposal.turn \
                and (proposal.value or "").casefold() != previous.value.casefold():
            session.trace.append(Trace(role="runtime", action="contradiction", status="ok", field=proposal.field,
                                       detail=f"turn {previous.turn} -> {proposal.turn}"))
        session.card[proposal.field] = Entry(value=proposal.value, source="extractor", turn=proposal.turn, quote=proposal.quote)
    session.trace.append(Trace(role=role, action="propose", field=proposal.field,
                               status="rejected" if reason else "accepted", detail=reason or ""))
    return reason


def review_proposals(session, proposals, agents, mode):
    for proposal in proposals:
        execute_proposal(session, proposal, agents, mode, "extractor", session.version)


def advance(session, reply, question=None):
    updated = session.model_copy(deep=True)
    start = perf_counter()
    if question:
        updated.turns.append(Turn(role="operator", text=question))
    updated.turns.append(Turn(role="caller", text=reply))
    agents = Agents(updated.provider, updated.trace)
    proposals = agents.extract(updated.turns)
    review_proposals(updated, proposals, agents, updated.mode)
    triage.observe(updated, agents)
    updated.question = use_next(updated, agents)
    updated.trace.append(Trace(role="runtime", action="turn", status="ok", elapsed_ms=round((perf_counter()-start)*1000, 2)))
    return updated


def correct(session, field, value):
    updated = session.model_copy(deep=True)
    updated.card[field] = Entry(value=value.strip() or None, source="operator")
    updated.trace.append(Trace(role="operator", action="correct", status="accepted", field=field))
    return updated


def reconnect(session):
    """Simulated call drop and callback. The next suggestion comes from the reconnection node."""
    updated = session.model_copy(deep=True)
    updated.trace.append(Trace(role="operator", action="reconnect", status="ok", detail=f"turns={len(updated.turns)}"))
    return updated
