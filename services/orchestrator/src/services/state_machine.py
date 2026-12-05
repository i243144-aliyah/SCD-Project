"""Pure transition table for the validate workflow state machine."""

from __future__ import annotations

from enum import StrEnum


class State(StrEnum):
    INTAKE = "INTAKE"
    AWAITING_ANSWER = "AWAITING_ANSWER"
    EVIDENCE = "EVIDENCE"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    FEATURES = "FEATURES"
    SCORING = "SCORING"
    VERDICT = "VERDICT"
    CHALLENGE = "CHALLENGE"
    WHATIF = "WHATIF"
    CARD = "CARD"
    DONE = "DONE"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class Event(StrEnum):
    START = "start"
    INPUT_OK = "input_ok"
    NEED_ANSWER = "need_answer"
    ANSWER_RECEIVED = "answer_received"
    EVIDENCE_READY = "evidence_ready"
    NEED_APPROVAL = "need_approval"
    APPROVED = "approved"
    DECLINED = "declined"
    FEATURES_READY = "features_ready"
    SCORES_READY = "scores_ready"
    VERDICT_READY = "verdict_ready"
    CHALLENGE_DONE = "challenge_done"
    WHATIF_DONE = "whatif_done"
    CARD_READY = "card_ready"
    ERROR = "error"
    CANCEL = "cancel"


TERMINAL_STATES: frozenset[State] = frozenset({State.DONE, State.FAILED, State.CANCELLED})

TRANSITIONS: dict[tuple[State, Event], State] = {
    (State.INTAKE, Event.INPUT_OK): State.EVIDENCE,
    (State.INTAKE, Event.NEED_ANSWER): State.AWAITING_ANSWER,
    (State.INTAKE, Event.ERROR): State.FAILED,
    (State.INTAKE, Event.CANCEL): State.CANCELLED,
    (State.AWAITING_ANSWER, Event.ANSWER_RECEIVED): State.INTAKE,
    (State.AWAITING_ANSWER, Event.ERROR): State.FAILED,
    (State.AWAITING_ANSWER, Event.CANCEL): State.CANCELLED,
    (State.EVIDENCE, Event.EVIDENCE_READY): State.FEATURES,
    (State.EVIDENCE, Event.NEED_APPROVAL): State.AWAITING_APPROVAL,
    (State.EVIDENCE, Event.ERROR): State.FAILED,
    (State.EVIDENCE, Event.CANCEL): State.CANCELLED,
    (State.AWAITING_APPROVAL, Event.APPROVED): State.EVIDENCE,
    (State.AWAITING_APPROVAL, Event.DECLINED): State.FEATURES,
    (State.AWAITING_APPROVAL, Event.ERROR): State.FAILED,
    (State.AWAITING_APPROVAL, Event.CANCEL): State.CANCELLED,
    (State.FEATURES, Event.FEATURES_READY): State.SCORING,
    (State.FEATURES, Event.ERROR): State.FAILED,
    (State.FEATURES, Event.CANCEL): State.CANCELLED,
    (State.SCORING, Event.SCORES_READY): State.VERDICT,
    (State.SCORING, Event.ERROR): State.FAILED,
    (State.SCORING, Event.CANCEL): State.CANCELLED,
    (State.VERDICT, Event.VERDICT_READY): State.CHALLENGE,
    (State.VERDICT, Event.ERROR): State.FAILED,
    (State.VERDICT, Event.CANCEL): State.CANCELLED,
    (State.CHALLENGE, Event.CHALLENGE_DONE): State.WHATIF,
    (State.CHALLENGE, Event.ERROR): State.FAILED,
    (State.CHALLENGE, Event.CANCEL): State.CANCELLED,
    (State.WHATIF, Event.WHATIF_DONE): State.CARD,
    (State.WHATIF, Event.ERROR): State.FAILED,
    (State.WHATIF, Event.CANCEL): State.CANCELLED,
    (State.CARD, Event.CARD_READY): State.DONE,
    (State.CARD, Event.ERROR): State.FAILED,
    (State.CARD, Event.CANCEL): State.CANCELLED,
}


def transition(current: State, event: Event) -> State | None:
    """Return the next state, or None if the transition is not defined."""
    return TRANSITIONS.get((current, event))
