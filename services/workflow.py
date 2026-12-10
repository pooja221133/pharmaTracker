from typing import Optional

# Legal one-step transitions only — no skipping
_TRANSITIONS: dict[str, Optional[str]] = {
    "New": "In Review",
    "In Review": "Closed",
    "Closed": None,
}


class WorkflowError(Exception):
    pass


def next_status(current: str) -> Optional[str]:
    """Return the one allowed next status, or None if terminal."""
    return _TRANSITIONS.get(current)


def transition_status(
    current: str,
    requested: str,
    hitl_approved: bool = False,
) -> str:
    """Validate and return the new status.

    Raises WorkflowError for illegal transitions or missing HITL approval.
    """
    if current not in _TRANSITIONS:
        raise WorkflowError(f"Unknown status: '{current}'.")

    allowed = _TRANSITIONS[current]

    if allowed is None:
        raise WorkflowError(
            f"'{current}' is a terminal status — no further transitions are permitted."
        )

    if requested != allowed:
        raise WorkflowError(
            f"Illegal transition: '{current}' → '{requested}'. "
            f"Only '{current}' → '{allowed}' is permitted."
        )

    if current == "In Review" and requested == "Closed" and not hitl_approved:
        raise WorkflowError(
            "Closing a report requires explicit HITL compliance approval. "
            "Check the approval box before proceeding."
        )

    return requested
