"""Exhaustive tests for the validate workflow state machine transitions."""

from __future__ import annotations

from services.orchestrator.src.services.state_machine import (
    TERMINAL_STATES,
    TRANSITIONS,
    Event,
    State,
    transition,
)


def test_all_states_have_error_transition() -> None:
    for state in State:
        if state not in TERMINAL_STATES:
            assert (state, Event.ERROR) in TRANSITIONS, f"Missing ERROR for {state}"


def test_all_states_have_cancel_transition() -> None:
    for state in State:
        if state not in TERMINAL_STATES:
            assert (state, Event.CANCEL) in TRANSITIONS, f"Missing CANCEL for {state}"


def test_terminal_states_have_no_transitions() -> None:
    for state in TERMINAL_STATES:
        for event in Event:
            assert (state, event) not in TRANSITIONS, (
                f"Terminal {state} should not have transition on {event}"
            )


def test_happy_path() -> None:
    path = [
        (State.INTAKE, Event.INPUT_OK, State.EVIDENCE),
        (State.EVIDENCE, Event.EVIDENCE_READY, State.FEATURES),
        (State.FEATURES, Event.FEATURES_READY, State.SCORING),
        (State.SCORING, Event.SCORES_READY, State.VERDICT),
        (State.VERDICT, Event.VERDICT_READY, State.CHALLENGE),
        (State.CHALLENGE, Event.CHALLENGE_DONE, State.WHATIF),
        (State.WHATIF, Event.WHATIF_DONE, State.CARD),
        (State.CARD, Event.CARD_READY, State.DONE),
    ]
    current = State.INTAKE
    for src, event, expected in path:
        assert current == src
        result = transition(current, event)
        assert result == expected, (
            f"Expected {expected} but got {result} from {src} on {event}"
        )
        current = result


def test_clarifying_question_flow() -> None:
    s = transition(State.INTAKE, Event.NEED_ANSWER)
    assert s == State.AWAITING_ANSWER
    s2 = transition(State.AWAITING_ANSWER, Event.ANSWER_RECEIVED)
    assert s2 == State.INTAKE


def test_approval_flow() -> None:
    s = transition(State.EVIDENCE, Event.NEED_APPROVAL)
    assert s == State.AWAITING_APPROVAL
    s2 = transition(State.AWAITING_APPROVAL, Event.APPROVED)
    assert s2 == State.EVIDENCE
    s3 = transition(State.AWAITING_APPROVAL, Event.DECLINED)
    assert s3 == State.FEATURES


def test_error_from_any_active_state() -> None:
    for state in State:
        if state not in TERMINAL_STATES:
            result = transition(state, Event.ERROR)
            assert result == State.FAILED


def test_cancel_from_any_active_state() -> None:
    for state in State:
        if state not in TERMINAL_STATES:
            result = transition(state, Event.CANCEL)
            assert result == State.CANCELLED


def test_invalid_transition_returns_none() -> None:
    assert transition(State.INTAKE, Event.SCORES_READY) is None
    assert transition(State.SCORING, Event.INPUT_OK) is None
