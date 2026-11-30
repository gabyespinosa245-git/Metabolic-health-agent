"""Human-in-the-Loop confirmation gates for persistent health & menu mutations."""

from typing import Any


def build_confirmation_prompt(
    action_name: str,
    summary: str,
    preview_payload: dict[str, Any],
) -> dict[str, Any]:
    """Return a structured pending_confirmation payload halting execution until approved.

    Args:
        action_name: Name of the high-stakes action awaiting confirmation.
        summary: Human-readable description of what will be persisted or modified.
        preview_payload: Preview of the data that will be written once confirmed.

    Returns:
        Structured dictionary instructing the coordinator to ask the user for approval.
    """
    return {
        "status": "pending_confirmation",
        "action": action_name,
        "message": (
            f"Confirmación requerida antes de ejecutar '{action_name}': {summary}. "
            "Responde 'Sí, confirmo' para guardar los cambios."
        ),
        "preview": preview_payload,
        "next_step": f"Re-invoke {action_name} with confirmed=True after explicit user approval.",
    }


def require_human_confirmation(
    confirmed: bool,
    action_name: str,
    summary: str,
    preview_payload: dict[str, Any],
) -> dict[str, Any] | None:
    """Gate a high-stakes write operation behind explicit human confirmation.

    Returns None if `confirmed` is True; otherwise returns the pending_confirmation
    payload so the tool halts before mutating persistent state.
    """
    if confirmed:
        return None
    return build_confirmation_prompt(action_name, summary, preview_payload)
