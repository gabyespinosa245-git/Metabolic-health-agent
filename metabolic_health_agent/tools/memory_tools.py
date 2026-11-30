"""Memory compaction tool for managing long-running conversational context."""

from typing import Any

from ..memory.compaction import compact_messages
from ..memory.store import get_memory_store
from ..observability.audit import trace_and_audit
from ..schemas.health_schemas import ToolErrorResponse, ToolSuccessResponse


@trace_and_audit("compact_session_memory")
def compact_session_memory(session_id: str = "default") -> dict[str, Any]:
    """Compact older conversation turns for a session into a persisted summary.

    Reduces context bloat while preserving recent turns verbatim and scrubbing PII.

    Args:
        session_id: Unique conversation session identifier.

    Returns:
        Dictionary summarizing turns compacted and estimated token savings.
    """
    if not session_id.strip():
        return ToolErrorResponse(
            error_code="INVALID_SESSION_ID",
            message="session_id cannot be empty.",
            recovery_instructions="Pass a non-empty session_id string (e.g., 'default').",
        ).model_dump()

    store = get_memory_store()
    messages = store.get_messages(session_id)
    result = compact_messages(messages)
    if result.compacted_summary:
        store.save_memory_summary(
            session_id,
            result.compacted_summary,
            result.original_turns - result.retained_turns,
        )

    return ToolSuccessResponse(
        message=f"Session '{session_id}' memory checked/compacted.",
        data={
            "session_id": session_id,
            "original_turns": result.original_turns,
            "retained_turns": result.retained_turns,
            "estimated_tokens_after": result.estimated_tokens_after,
            "summary_created": bool(result.compacted_summary),
        },
    ).model_dump()
