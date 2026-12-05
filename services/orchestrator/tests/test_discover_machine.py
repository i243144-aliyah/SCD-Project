"""Exhaustive tests for the Discover workflow state machine."""

from __future__ import annotations

from services.orchestrator.src.services.discover_machine import (
    D_TERMINAL,
    D_TRANSITIONS,
    DEvent,
    DState,
    d_transition,
)


def test_all_states_have_error_transition() -> None:
    for state in DState:
        if state not in D_TERMINAL:
            assert (state, DEvent.ERROR) in D_TRANSITIONS, (
                f"Missing ERROR for {state}"
            )


def test_all_states_have_cancel_transition() -> None:
    for state in DState:
        if state not in D_TERMINAL:
            assert (state, DEvent.CANCEL) in D_TRANSITIONS, (
                f"Missing CANCEL for {state}"
            )


def test_terminal_states_have_no_transitions() -> None:
    for state in D_TERMINAL:
        for event in DEvent:
            assert (state, event) not in D_TRANSITIONS, (
                f"Terminal {state} should not have transition on {event}"
            )


def test_happy_path() -> None:
    path = [
        (DState.PROFILE, DEvent.PROFILE_OK, DState.NICHES),
        (DState.NICHES, DEvent.NICHES_READY, DState.IDEATE),
        (DState.IDEATE, DEvent.IDEAS_READY, DState.GAP),
        (DState.GAP, DEvent.GAP_READY, DState.SKEPTIC),
        (DState.SKEPTIC, DEvent.SKEPTIC_DONE, DState.CRITIC),
        (DState.CRITIC, DEvent.CRITIC_DONE, DState.DECIDE),
        (DState.DECIDE, DEvent.DECIDED, DState.SELECT),
        (DState.SELECT, DEvent.SELECTED, DState.VALIDATE),
        (DState.VALIDATE, DEvent.VALIDATED, DState.RANK),
        (DState.RANK, DEvent.RANKED, DState.RESULT),
    ]
    current = DState.PROFILE
    for src, event, expected in path:
        assert current == src
        result = d_transition(current, event)
        assert result == expected, (
            f"Expected {expected} but got {result} from {src} on {event}"
        )
        current = result


def test_loop_back_path() -> None:
    s = d_transition(DState.DECIDE, DEvent.LOOP_BACK)
    assert s == DState.REVISE
    s2 = d_transition(DState.REVISE, DEvent.REVISED)
    assert s2 == DState.SKEPTIC


def test_error_from_any_active_state() -> None:
    for state in DState:
        if state not in D_TERMINAL:
            result = d_transition(state, DEvent.ERROR)
            assert result == DState.FAILED


def test_cancel_from_any_active_state() -> None:
    for state in DState:
        if state not in D_TERMINAL:
            result = d_transition(state, DEvent.CANCEL)
            assert result == DState.CANCELLED


def test_invalid_transition_returns_none() -> None:
    assert d_transition(DState.PROFILE, DEvent.RANKED) is None
    assert d_transition(DState.RANK, DEvent.PROFILE_OK) is None
