"""Strategic Model Routing for ADK sub-agents.

Routes lightweight extraction, formatting, and dashboard tasks to Gemini Flash,
while routing complex nutritional planning and clinical risk synthesis to Gemini Pro.
"""

from enum import Enum
from .settings import get_settings


class ModelRole(str, Enum):
    """Logical roles mapped to specific Gemini models."""

    COORDINATOR = "coordinator"
    MEAL_PLANNER = "meal_planner"
    INBODY_TRACKER = "inbody_tracker"
    LAB_ANALYZER = "lab_analyzer"
    SUMMARIZER = "summarizer"


def get_model_for_role(role: ModelRole) -> str:
    """Return the optimal Gemini model identifier for a given agent role.

    Args:
        role: The functional role of the agent or background task.

    Returns:
        Model identifier string (e.g., 'gemini-2.5-flash' or 'gemini-2.5-pro').
    """
    settings = get_settings()
    reasoning_roles = {ModelRole.MEAL_PLANNER, ModelRole.LAB_ANALYZER}
    if role in reasoning_roles:
        return settings.model_reasoning
    return settings.model_fast
