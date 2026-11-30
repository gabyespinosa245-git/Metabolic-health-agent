"""Google ADK multi-agent orchestration: Coordinator, Specialists, and Sunday Pipeline."""

from typing import Any

from google.adk.agents import LlmAgent, SequentialAgent

from .config.models import ModelRole, get_model_for_role
from .guardrails.policy import evaluate_input_guardrails, evaluate_output_guardrails
from .memory.async_memory import AsyncMemoryManager
from .memory.store import get_memory_store
from .observability.logger import get_logger
from .observability.tracing import init_tracing
from .prompts import (
    COORDINATOR_INSTRUCTION,
    INBODY_TRACKER_INSTRUCTION,
    LAB_ANALYZER_INSTRUCTION,
    MEAL_PLANNER_INSTRUCTION,
)
from .tools.dashboard_tools import render_metabolic_dashboard_html
from .tools.inbody_tools import get_inbody_progress_dashboard, record_inbody_assessment
from .tools.lab_tools import analyze_lab_panel_out_of_range, get_out_of_range_risk_and_actions
from .tools.meal_tools import generate_sunday_weekly_meal_plan, get_nutritionist_equivalencies
from .tools.memory_tools import compact_session_memory

init_tracing()
_logger = get_logger("metabolic_health_agent.orchestrator")
_async_memory = AsyncMemoryManager()


def before_model_guardrail(callback_context: Any, llm_request: Any) -> Any:
    """ADK before_model_callback enforcing input guardrails and logging."""
    contents = getattr(llm_request, "contents", None) or []
    if contents:
        last = contents[-1]
        parts = getattr(last, "parts", None) or []
        text = " ".join(getattr(p, "text", "") or "" for p in parts)
        if text:
            res = evaluate_input_guardrails(text)
            if not res.allowed:
                _logger.warning(
                    "blocked_by_input_guardrail",
                    extra={"extra_meta": {"violations": res.violations}},
                )
    return None


def after_model_guardrail(callback_context: Any, llm_response: Any) -> Any:
    """ADK after_model_callback enforcing output guardrails & async memory consolidation."""
    content = getattr(llm_response, "content", None)
    parts = getattr(content, "parts", None) or []
    for part in parts:
        text = getattr(part, "text", None)
        if text:
            res = evaluate_output_guardrails(text)
            part.text = res.sanitized_text
            session_id = getattr(callback_context, "session_id", "default") or "default"
            get_memory_store().append_message(session_id, "assistant", res.sanitized_text)
            _async_memory.schedule_consolidation(session_id)
    return None


meal_planner_agent = LlmAgent(
    name="meal_planner_agent",
    model=get_model_for_role(ModelRole.MEAL_PLANNER),
    description=(
        "Creates Sunday-to-Saturday weekly meal plans using exact nutritionist "
        "equivalencies (Cena Normal vs. Cena Yogurt) for insulin resistance."
    ),
    instruction=MEAL_PLANNER_INSTRUCTION,
    tools=[get_nutritionist_equivalencies, generate_sunday_weekly_meal_plan],
)

inbody_tracker_agent = LlmAgent(
    name="inbody_tracker_agent",
    model=get_model_for_role(ModelRole.INBODY_TRACKER),
    description=(
        "Tracks InBody body composition sessions, computes progress deltas, "
        "and generates the interactive HTML dashboard."
    ),
    instruction=INBODY_TRACKER_INSTRUCTION,
    tools=[
        record_inbody_assessment,
        get_inbody_progress_dashboard,
        render_metabolic_dashboard_html,
    ],
)

lab_analyzer_agent = LlmAgent(
    name="lab_analyzer_agent",
    model=get_model_for_role(ModelRole.LAB_ANALYZER),
    description=(
        "Analyzes clinical laboratory panels, displays out-of-range tables, and "
        "explains health risks and recommended mitigation actions."
    ),
    instruction=LAB_ANALYZER_INSTRUCTION,
    tools=[analyze_lab_panel_out_of_range, get_out_of_range_risk_and_actions],
)

sunday_review_pipeline = SequentialAgent(
    name="sunday_review_pipeline",
    description=(
        "Sequential Sunday workflow: evaluates InBody progress, checks out-of-range "
        "lab biomarkers, and prepares the upcoming weekly meal plan."
    ),
    sub_agents=[inbody_tracker_agent, lab_analyzer_agent, meal_planner_agent],
)

root_agent = LlmAgent(
    name="metabolic_health_coordinator",
    model=get_model_for_role(ModelRole.COORDINATOR),
    description=(
        "Coordinator agent for insulin resistance & prediabetes tracking: "
        "Sunday meal planning, InBody progress dashboard, and lab out-of-range analysis."
    ),
    instruction=COORDINATOR_INSTRUCTION,
    tools=[compact_session_memory, render_metabolic_dashboard_html],
    sub_agents=[
        meal_planner_agent,
        inbody_tracker_agent,
        lab_analyzer_agent,
        sunday_review_pipeline,
    ],
    before_model_callback=before_model_guardrail,
    after_model_callback=after_model_guardrail,
)
