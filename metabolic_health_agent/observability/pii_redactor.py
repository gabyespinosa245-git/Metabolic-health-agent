"""Active PII redaction for logs, traces, and persisted memory."""

import re
from typing import Any

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b")
_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{2,3}\)?[-.\s]?){2}\d{4}\b")
_CURP_RE = re.compile(r"\b[A-Z]{4}\d{6}[HM][A-Z]{5}[A-Z0-9]\d\b")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_DOB_RE = re.compile(
    r"(?i)(?:f\.?\s*nacimiento|dob|birth\s*date|fecha\s*de\s*nacimiento)\s*[:\-]?\s*\d{2}[/-]\d{2}[/-]\d{4}"
)
_PATIENT_NAME_RE = re.compile(
    r"(?i)(?:paciente|patient\s*name|nombre)\s*[:\-]\s*([A-Za-zÁÉÍÓÚÑáéíóúñ ]{3,60})"
)
_ORDER_ID_RE = re.compile(r"(?i)(?:expediente|no\.?\s*de\s*orden|order\s*id)\s*[:\-]?\s*\d{6,16}")


def redact_pii(text: str) -> str:
    """Scrub sensitive PII/PHI patterns from text before logging or memory storage.

    Redacts emails, phone numbers, CURP/SSN identifiers, birthdates, patient names,
    and lab order/expediente numbers.

    Args:
        text: Raw text potentially containing sensitive personal or health identifiers.

    Returns:
        Sanitized text with PII replaced by typed redaction tokens.
    """
    if not text:
        return text
    sanitized = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    sanitized = _CURP_RE.sub("[REDACTED_CURP]", sanitized)
    sanitized = _SSN_RE.sub("[REDACTED_SSN]", sanitized)
    sanitized = _DOB_RE.sub("[REDACTED_DOB]", sanitized)
    sanitized = _PATIENT_NAME_RE.sub("Paciente: [REDACTED_NAME]", sanitized)
    sanitized = _ORDER_ID_RE.sub("[REDACTED_ORDER_ID]", sanitized)
    sanitized = _PHONE_RE.sub("[REDACTED_PHONE]", sanitized)
    return sanitized


def redact_structure(data: Any) -> Any:
    """Recursively redact PII inside dicts, lists, and strings.

    Args:
        data: Arbitrary JSON-serializable object.

    Returns:
        A deep-copied structure with all string values scrubbed of PII.
    """
    if isinstance(data, str):
        return redact_pii(data)
    if isinstance(data, dict):
        sensitive_keys = {"patient_name", "full_name", "email", "phone", "dob", "birth_date"}
        return {
            k: ("[REDACTED]" if k.lower() in sensitive_keys else redact_structure(v))
            for k, v in data.items()
        }
    if isinstance(data, list):
        return [redact_structure(item) for item in data]
    return data
