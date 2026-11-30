"""Structured JSON logging with automatic PII scrubbing and OTel trace correlation."""

import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any

from opentelemetry import trace

from .pii_redactor import redact_pii, redact_structure


class StructuredJsonFormatter(logging.Formatter):
    """Formats log records as single-line JSON with trace context and PII redaction."""

    def format(self, record: logging.LogRecord) -> str:
        span = trace.get_current_span()
        span_ctx = span.get_span_context() if span else None
        trace_id = (
            format(span_ctx.trace_id, "032x")
            if span_ctx and span_ctx.is_valid
            else None
        )
        span_id = (
            format(span_ctx.span_id, "016x")
            if span_ctx and span_ctx.is_valid
            else None
        )

        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_pii(record.getMessage()),
            "trace_id": trace_id,
            "span_id": span_id,
        }
        extra_meta = getattr(record, "extra_meta", None)
        if extra_meta is not None:
            payload["metadata"] = redact_structure(extra_meta)
        if record.exc_info:
            payload["exception"] = redact_pii(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False, default=str)


def get_logger(name: str = "metabolic_health_agent", level: str = "INFO") -> logging.Logger:
    """Return a configured structured JSON logger.

    Args:
        name: Logger namespace.
        level: Logging level string (e.g., 'INFO', 'DEBUG').

    Returns:
        Configured `logging.Logger` emitting JSON lines to stdout.
    """
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(StructuredJsonFormatter())
        logger.addHandler(handler)
        logger.propagate = False
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    return logger
