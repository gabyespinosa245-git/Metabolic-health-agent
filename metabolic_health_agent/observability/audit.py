"""Intent vs. Outcome audit capture and OpenTelemetry span decorator."""

import functools
import inspect
import time
from typing import Any, Callable, TypeVar

from .logger import get_logger
from .pii_redactor import redact_structure
from .tracing import get_tracer

F = TypeVar("F", bound=Callable[..., Any])
_logger = get_logger("metabolic_health_agent.audit")
_tracer = get_tracer("metabolic_health_agent.audit")


def capture_intent_and_outcome(
    action_name: str,
    intended_args: dict[str, Any],
    outcome_status: str,
    outcome_summary: str,
    duration_ms: float,
) -> None:
    """Emit a structured audit log linking intended action before execution to actual outcome.

    Args:
        action_name: Name of the tool or agent step executed.
        intended_args: Sanitized arguments representing the agent's intended action.
        outcome_status: Result status ('success', 'pending_confirmation', 'error').
        outcome_summary: Concise summary of the actual result.
        duration_ms: Execution latency in milliseconds.
    """
    _logger.info(
        "audit_intent_vs_outcome",
        extra={
            "extra_meta": {
                "event": "intent_vs_outcome",
                "action": action_name,
                "intended_action": {
                    "tool": action_name,
                    "arguments": redact_structure(intended_args),
                },
                "actual_outcome": {
                    "status": outcome_status,
                    "summary": outcome_summary,
                    "duration_ms": round(duration_ms, 2),
                },
            }
        },
    )


def trace_and_audit(action_name: str | None = None) -> Callable[[F], F]:
    """Decorator that wraps a tool function with an OTel span and intent-vs-outcome logging.

    Args:
        action_name: Optional override for the span/audit action name.

    Returns:
        Wrapped function with distributed tracing and audit logging.
    """

    def decorator(func: F) -> F:
        name = action_name or func.__name__

        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            sig = inspect.signature(func)
            bound = sig.bind_partial(*args, **kwargs)
            bound.apply_defaults()
            intended_args = redact_structure(dict(bound.arguments))

            _logger.info(
                "intended_action_start",
                extra={"extra_meta": {"action": name, "intended_args": intended_args}},
            )
            start = time.perf_counter()
            with _tracer.start_as_current_span(f"tool.{name}") as span:
                span.set_attribute("tool.name", name)
                try:
                    result = func(*args, **kwargs)
                    duration_ms = (time.perf_counter() - start) * 1000
                    status = (
                        result.get("status", "success")
                        if isinstance(result, dict)
                        else "success"
                    )
                    summary = (
                        str(result.get("message", "Completed"))
                        if isinstance(result, dict)
                        else "Completed"
                    )
                    span.set_attribute("tool.outcome_status", status)
                    span.set_attribute("tool.duration_ms", round(duration_ms, 2))
                    capture_intent_and_outcome(
                        name, intended_args, status, summary, duration_ms
                    )
                    return result
                except Exception as exc:
                    duration_ms = (time.perf_counter() - start) * 1000
                    span.record_exception(exc)
                    span.set_attribute("tool.outcome_status", "error")
                    capture_intent_and_outcome(
                        name, intended_args, "error", str(exc), duration_ms
                    )
                    raise

        return wrapper  # type: ignore[return-value]

    return decorator
