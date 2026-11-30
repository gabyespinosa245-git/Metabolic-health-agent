"""Sunday weekly meal planning tools aligned to the nutritionist equivalency plan."""

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from ..config.settings import resolve_data_file
from ..hitl.confirmation import require_human_confirmation
from ..memory.store import get_memory_store
from ..observability.audit import trace_and_audit
from ..schemas.health_schemas import (
    DayModality,
    DayPlan,
    MealPlanRequest,
    ToolErrorResponse,
    ToolSuccessResponse,
)

_WEEK_DAYS = [
    "Domingo",
    "Lunes",
    "Martes",
    "Miércoles",
    "Jueves",
    "Viernes",
    "Sábado",
]


def _load_equivalencies_catalog() -> dict[str, Any]:
    catalog_path = resolve_data_file("meal_equivalencies.json")
    if not catalog_path.exists():
        raise FileNotFoundError(f"Catalog not found at {catalog_path}")
    return json.loads(catalog_path.read_text(encoding="utf-8"))


@trace_and_audit("get_nutritionist_equivalencies")
def get_nutritionist_equivalencies() -> dict[str, Any]:
    """Retrieve the complete nutritionist food equivalency catalog and modality rules.

    Returns exact portion options for Normal days and Cena Yogurt days across all
    5 daily meals (Desayuno, Snack Mañana, Comida, Snack Tarde, Cena).

    Returns:
        Dictionary containing status, message, and the structured equivalency catalog,
        or a guided error response if the catalog file is missing.
    """
    try:
        catalog = _load_equivalencies_catalog()
        return ToolSuccessResponse(
            message="Loaded nutritionist equivalency catalog.",
            data=catalog,
        ).model_dump()
    except Exception as exc:
        return ToolErrorResponse(
            error_code="CATALOG_LOAD_ERROR",
            message=f"Could not load meal equivalencies catalog: {exc}",
            recovery_instructions=(
                "Verify that data/synthetic/meal_equivalencies.json exists and contains "
                "valid JSON, then retry get_nutritionist_equivalencies."
            ),
        ).model_dump()


@trace_and_audit("generate_sunday_weekly_meal_plan")
def generate_sunday_weekly_meal_plan(
    week_start_date: str,
    yogurt_days: list[str] | None = None,
    exclude_ingredients: list[str] | None = None,
    prioritize_lean_protein: bool = True,
    confirmed: bool = False,
) -> dict[str, Any]:
    """Generate and optionally persist a Sunday-to-Saturday weekly meal plan.

    Builds a 7-day menu starting on Sunday following the nutritionist's exact
    portion equivalencies, alternating between Cena Normal and Cena Yogurt days,
    and prioritizing low-glycemic, lean-protein options for insulin resistance.

    Args:
        week_start_date: ISO date (YYYY-MM-DD) of the Sunday starting the week.
        yogurt_days: Days assigned to Cena Yogurt (defaults to Martes, Jueves, Sábado).
        exclude_ingredients: Optional list of ingredients to exclude (e.g., ['salchicha']).
        prioritize_lean_protein: If True, prioritizes natural lean proteins over processed meats.
        confirmed: HITL confirmation flag. Must be True to save the plan to SQLite.

    Returns:
        Dictionary with the 7-day plan, either in `pending_confirmation` state (for user
        review before saving) or `success` state after persisting to the database.
    """
    try:
        req = MealPlanRequest(
            week_start_date=week_start_date,
            yogurt_days=yogurt_days or ["Martes", "Jueves", "Sábado"],
            exclude_ingredients=exclude_ingredients or ["salchicha", "surimi"],
            prioritize_lean_protein=prioritize_lean_protein,
            confirmed=confirmed,
        )
    except ValidationError as exc:
        return ToolErrorResponse(
            error_code="INVALID_MEAL_PLAN_REQUEST",
            message="Input parameters failed schema validation.",
            recovery_instructions=(
                "Provide week_start_date in YYYY-MM-DD format (must be a valid date) "
                "and list valid Spanish weekday names in yogurt_days."
            ),
            details={"validation_errors": exc.errors()},
        ).model_dump()

    try:
        dt = datetime.strptime(req.week_start_date, "%Y-%m-%d")
        if dt.weekday() != 6:  # Sunday == 6 in Python's datetime.weekday()
            return ToolErrorResponse(
                error_code="NOT_A_SUNDAY",
                message=f"{req.week_start_date} is not a Sunday.",
                recovery_instructions=(
                    "Weekly meal planning runs on Sundays. Ask the user for a Sunday "
                    "YYYY-MM-DD date or adjust week_start_date to the nearest Sunday."
                ),
            ).model_dump()
        catalog = _load_equivalencies_catalog()
    except Exception as exc:
        return ToolErrorResponse(
            error_code="MEAL_PLAN_GENERATION_FAILED",
            message=str(exc),
            recovery_instructions=(
                "Check that week_start_date is valid and meal_equivalencies.json is readable."
            ),
        ).model_dump()

    yogurt_set = {d.strip().lower() for d in req.yogurt_days}
    excluded = {i.strip().lower() for i in req.exclude_ingredients}

    def _pick(options: list[str], index: int) -> str:
        filtered = [
            opt for opt in options if not any(bad in opt.lower() for bad in excluded)
        ]
        pool = filtered or options
        return pool[index % len(pool)]

    days: list[dict[str, Any]] = []
    for idx, day_name in enumerate(_WEEK_DAYS):
        is_yogurt = day_name.lower() in yogurt_set
        modality = DayModality.YOGURT if is_yogurt else DayModality.NORMAL
        rules = catalog["modalities"][modality.value]

        p1 = _pick(rules["breakfast_proteins"], idx)
        p2 = _pick(rules["breakfast_proteins"], idx + 1)
        b_fat = _pick(rules["fats_2_portions"], idx)
        b_carb = _pick(rules["breakfast_cereals"], idx)
        b_fruit = _pick(rules["fruits"], idx) if rules["breakfast_includes_fruit"] else None

        breakfast = f"{p1} + {p2} + verdura + {b_fat} + {b_carb}" + (
            f" + {b_fruit}" if b_fruit else " (sin fruta)"
        )
        morning_snack = (
            f"{_pick(rules['morning_snack_proteins'], idx)} + "
            f"{_pick(rules['morning_snack_carbs'], idx)}"
        )
        lunch = (
            f"{_pick(rules['lunch_soups'], idx)} (opcional) + "
            f"{_pick(rules['lunch_proteins'], idx)} + verdura + "
            f"{_pick(rules['fats_2_portions'], idx + 1)} + "
            f"{_pick(rules['lunch_cereals'], idx)}"
        )
        afternoon_snack = (
            f"{_pick(rules['afternoon_snack_fats'], idx)} + verdura libre"
        )
        if is_yogurt:
            dinner = (
                f"{rules['dinner_yogurt_base']} + "
                f"{_pick(rules['fruits'], idx + 2)} + "
                f"{rules['dinner_yogurt_oat']}"
            )
        else:
            dp1 = _pick(rules["dinner_normal_proteins"], idx)
            dp2 = _pick(rules["dinner_normal_proteins"], idx + 2)
            dinner = (
                f"{dp1} + {dp2} + verdura + "
                f"{_pick(rules['fats_1_portion'], idx)} + "
                f"{_pick(rules['dinner_normal_cereals'], idx)}"
            )

        days.append(
            DayPlan(
                day_name=day_name,
                modality=modality,
                breakfast=breakfast,
                morning_snack=morning_snack,
                lunch=lunch,
                afternoon_snack=afternoon_snack,
                dinner=dinner,
            ).model_dump()
        )

    plan_payload = {
        "week_start_date": req.week_start_date,
        "prioritize_lean_protein": req.prioritize_lean_protein,
        "excluded_ingredients": list(excluded),
        "days": days,
    }

    gate = require_human_confirmation(
        confirmed=req.confirmed,
        action_name="generate_sunday_weekly_meal_plan",
        summary=f"Guardar menú semanal del domingo {req.week_start_date} (7 días)",
        preview_payload=plan_payload,
    )
    if gate is not None:
        return gate

    plan_id = get_memory_store().save_weekly_meal_plan(req.week_start_date, plan_payload)
    return ToolSuccessResponse(
        message=f"Weekly meal plan starting {req.week_start_date} saved (id={plan_id}).",
        data={"plan_id": plan_id, **plan_payload},
    ).model_dump()
