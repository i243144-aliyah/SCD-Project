"""Pure transition table for the Discover workflow state machine."""

from __future__ import annotations

from enum import StrEnum


class DState(StrEnum):
    PROFILE = "PROFILE"
    NICHES = "NICHES"
    IDEATE = "IDEATE"
    GAP = "GAP"
    SKEPTIC = "SKEPTIC"
    CRITIC = "CRITIC"
    DECIDE = "DECIDE"
    REVISE = "REVISE"
    SELECT = "SELECT"
    VALIDATE = "VALIDATE"
    RANK = "RANK"
    RESULT = "RESULT"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class DEvent(StrEnum):
    PROFILE_OK = "profile_ok"
    NICHES_READY = "niches_ready"
    IDEAS_READY = "ideas_ready"
    GAP_READY = "gap_ready"
    SKEPTIC_DONE = "skeptic_done"
    CRITIC_DONE = "critic_done"
    DECIDED = "decided"
    REVISED = "revised"
    SELECTED = "selected"
    VALIDATED = "validated"
    RANKED = "ranked"
    ERROR = "error"
    CANCEL = "cancel"
    LOOP_BACK = "loop_back"


D_TERMINAL: frozenset[DState] = frozenset({DState.RESULT, DState.FAILED, DState.CANCELLED})

D_TRANSITIONS: dict[tuple[DState, DEvent], DState] = {
    (DState.PROFILE, DEvent.PROFILE_OK): DState.NICHES,
    (DState.PROFILE, DEvent.ERROR): DState.FAILED,
    (DState.PROFILE, DEvent.CANCEL): DState.CANCELLED,
    (DState.NICHES, DEvent.NICHES_READY): DState.IDEATE,
    (DState.NICHES, DEvent.ERROR): DState.FAILED,
    (DState.NICHES, DEvent.CANCEL): DState.CANCELLED,
    (DState.IDEATE, DEvent.IDEAS_READY): DState.GAP,
    (DState.IDEATE, DEvent.ERROR): DState.FAILED,
    (DState.IDEATE, DEvent.CANCEL): DState.CANCELLED,
    (DState.GAP, DEvent.GAP_READY): DState.SKEPTIC,
    (DState.GAP, DEvent.ERROR): DState.FAILED,
    (DState.GAP, DEvent.CANCEL): DState.CANCELLED,
    (DState.SKEPTIC, DEvent.SKEPTIC_DONE): DState.CRITIC,
    (DState.SKEPTIC, DEvent.ERROR): DState.FAILED,
    (DState.SKEPTIC, DEvent.CANCEL): DState.CANCELLED,
    (DState.CRITIC, DEvent.CRITIC_DONE): DState.DECIDE,
    (DState.CRITIC, DEvent.ERROR): DState.FAILED,
    (DState.CRITIC, DEvent.CANCEL): DState.CANCELLED,
    (DState.DECIDE, DEvent.DECIDED): DState.SELECT,
    (DState.DECIDE, DEvent.LOOP_BACK): DState.REVISE,
    (DState.DECIDE, DEvent.ERROR): DState.FAILED,
    (DState.DECIDE, DEvent.CANCEL): DState.CANCELLED,
    (DState.REVISE, DEvent.REVISED): DState.SKEPTIC,
    (DState.REVISE, DEvent.ERROR): DState.FAILED,
    (DState.REVISE, DEvent.CANCEL): DState.CANCELLED,
    (DState.SELECT, DEvent.SELECTED): DState.VALIDATE,
    (DState.SELECT, DEvent.ERROR): DState.FAILED,
    (DState.SELECT, DEvent.CANCEL): DState.CANCELLED,
    (DState.VALIDATE, DEvent.VALIDATED): DState.RANK,
    (DState.VALIDATE, DEvent.ERROR): DState.FAILED,
    (DState.VALIDATE, DEvent.CANCEL): DState.CANCELLED,
    (DState.RANK, DEvent.RANKED): DState.RESULT,
    (DState.RANK, DEvent.ERROR): DState.FAILED,
    (DState.RANK, DEvent.CANCEL): DState.CANCELLED,
}


def d_transition(current: DState, event: DEvent) -> DState | None:
    """Return the next state, or None if the transition is not defined."""
    return D_TRANSITIONS.get((current, event))
