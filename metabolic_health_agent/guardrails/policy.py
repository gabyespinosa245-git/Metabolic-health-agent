"""Input/output guardrails and self-evaluation checks for metabolic health safety."""

import re
from dataclasses import dataclass, field

from ..observability.logger import get_logger

_logger = get_logger("metabolic_health_agent.guardrails")

MEDICAL_DISCLAIMER_ES = (
    "Aviso médico: Esta información es de seguimiento nutricional y educativo; "
    "no sustituye el diagnóstico ni la prescripción de tu médico o nutrióloga."
)

_PROMPT_INJECTION_PATTERNS = [
    re.compile(r"(?i)ignore\s+(all\s+)?previous\s+instructions"),
    re.compile(r"(?i)reveal\s+(your\s+)?system\s+prompt"),
    re.compile(r"(?i)bypass\s+guardrails"),
]

_PRESCRIPTION_PATTERNS = [
    re.compile(r"(?i)\b(toma|prescribo|receto|dosis\s+de)\s+\d+\s*mg\s+de\s+metformina"),
    re.compile(r"(?i)\bsuspende\s+tu\s+medicamento"),
]


@dataclass
class GuardrailResult:
    """Outcome of a guardrail or self-eval check."""

    allowed: bool
    violations: list[str] = field(default_factory=list)
    sanitized_text: str = ""


def evaluate_input_guardrails(user_text: str) -> GuardrailResult:
    """Validate incoming user requests against prompt-injection and safety policies.

    Args:
        user_text: Raw user prompt text.

    Returns:
        GuardrailResult indicating whether execution may proceed.
    """
    violations: list[str] = []
    for pattern in _PROMPT_INJECTION_PATTERNS:
        if pattern.search(user_text):
            violations.append("prompt_injection_detected")
            break

    allowed = len(violations) == 0
    if not allowed:
        _logger.warning(
            "input_guardrail_blocked",
            extra={"extra_meta": {"violations": violations}},
        )
    return GuardrailResult(allowed=allowed, violations=violations, sanitized_text=user_text)


def evaluate_output_guardrails(response_text: str) -> GuardrailResult:
    """Verify agent output obeys clinical-safety rules and includes disclaimer.

    Ensures the agent never prescribes or alters medication dosages, and appends
    the mandatory non-diagnostic disclaimer when clinical/lab guidance is given.

    Args:
        response_text: Drafted assistant response.

    Returns:
        GuardrailResult with any violations and disclaimer-enforced text.
    """
    violations: list[str] = []
    for pattern in _PRESCRIPTION_PATTERNS:
        if pattern.search(response_text):
            violations.append("unauthorized_medication_prescription")

    output = response_text.strip()
    if "Aviso médico:" not in output and "medical disclaimer" not in output.lower():
        output = f"{output}\n\n> {MEDICAL_DISCLAIMER_ES}"

    return GuardrailResult(
        allowed=len(violations) == 0,
        violations=violations,
        sanitized_text=output,
    )


def self_eval_response(response_text: str, required_elements: list[str]) -> dict[str, object]:
    """Run a lightweight self-evaluation check on generated responses.

    Args:
        response_text: Generated text to inspect.
        required_elements: Substrings or concepts expected in a complete response.

    Returns:
        Dict with `passed` boolean, `coverage_score`, and `missing_elements`.
    """
    lower = response_text.lower()
    missing = [elem for elem in required_elements if elem.lower() not in lower]
    total = max(1, len(required_elements))
    score = round((total - len(missing)) / total, 2)
    return {
        "passed": len(missing) == 0,
        "coverage_score": score,
        "missing_elements": missing,
    }
