"""InBody body composition tracking and longitudinal dashboard generation tools."""

import json
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from ..config.settings import resolve_data_file
from ..hitl.confirmation import require_human_confirmation
from ..memory.store import get_memory_store
from ..observability.audit import trace_and_audit
from ..schemas.health_schemas import (
    InBodyDelta,
    InBodyRecordInput,
    ToolErrorResponse,
    ToolSuccessResponse,
)

_INBODY_SPECS = [
    ("weight_kg", "Peso", "kg", "44.5 - 60.2", "lower"),
    ("skeletal_muscle_mass_kg", "Masa de Músculo Esquelético (MME)", "kg", "21.0 - 26.0", "higher"),
    ("body_fat_mass_kg", "Masa Grasa Corporal", "kg", "10.5 - 16.7", "lower"),
    ("body_fat_percent", "Porcentaje de Grasa Corporal (PGC)", "%", "18.0 - 28.0", "lower"),
    ("visceral_fat_level", "Nivel de Grasa Visceral", "nivel", "1 - 9", "lower"),
    ("waist_hip_ratio", "Relación Cintura-Cadera", "ratio", "0.75 - 0.85", "lower"),
    ("total_body_water_l", "Agua Corporal Total", "L", "26.7 - 32.6", "higher"),
    ("basal_metabolic_rate_kcal", "Tasa Metabólica Basal", "kcal", "1350 - 1630", "higher"),
    ("inbody_score", "Puntuación InBody", "pts", ">= 75", "higher"),
]


def _seed_synthetic_inbody_if_empty() -> list[dict[str, Any]]:
    store = get_memory_store()
    records = store.list_inbody_records()
    if records:
        return records

    seed_path = resolve_data_file("inbody_history.json")
    if seed_path.exists():
        seed_records = json.loads(seed_path.read_text(encoding="utf-8"))
        for rec in seed_records:
            store.upsert_inbody_record(rec["test_date"], rec)
        return store.list_inbody_records()
    return []


@trace_and_audit("record_inbody_assessment")
def record_inbody_assessment(
    test_date: str,
    weight_kg: float,
    skeletal_muscle_mass_kg: float,
    body_fat_mass_kg: float,
    body_fat_percent: float,
    visceral_fat_level: int,
    waist_hip_ratio: float,
    total_body_water_l: float,
    basal_metabolic_rate_kcal: int,
    inbody_score: int,
    confirmed: bool = False,
) -> dict[str, Any]:
    """Validate and record a new InBody body composition session into persistent memory.

    Requires explicit human confirmation (`confirmed=True`) before committing to SQLite.

    Args:
        test_date: ISO date (YYYY-MM-DD) of the InBody measurement.
        weight_kg: Total body weight in kilograms.
        skeletal_muscle_mass_kg: Skeletal muscle mass (MME) in kilograms.
        body_fat_mass_kg: Body fat mass in kilograms.
        body_fat_percent: Body fat percentage (PGC %).
        visceral_fat_level: Visceral fat level (integer 1-30).
        waist_hip_ratio: Waist-to-hip ratio.
        total_body_water_l: Total body water in liters.
        basal_metabolic_rate_kcal: Basal metabolic rate in kcal.
        inbody_score: Overall InBody score.
        confirmed: HITL confirmation flag. Must be True to persist the record.

    Returns:
        Dictionary with `pending_confirmation` preview or `success` confirmation.
    """
    try:
        record = InBodyRecordInput(
            test_date=test_date,
            weight_kg=weight_kg,
            skeletal_muscle_mass_kg=skeletal_muscle_mass_kg,
            body_fat_mass_kg=body_fat_mass_kg,
            body_fat_percent=body_fat_percent,
            visceral_fat_level=visceral_fat_level,
            waist_hip_ratio=waist_hip_ratio,
            total_body_water_l=total_body_water_l,
            basal_metabolic_rate_kcal=basal_metabolic_rate_kcal,
            inbody_score=inbody_score,
            confirmed=confirmed,
        )
    except ValidationError as exc:
        return ToolErrorResponse(
            error_code="INVALID_INBODY_RECORD",
            message="One or more InBody metrics failed physiological range validation.",
            recovery_instructions=(
                "Verify test_date is YYYY-MM-DD and all InBody metrics are positive "
                "numbers within physiological bounds, then retry."
            ),
            details={"validation_errors": exc.errors()},
        ).model_dump()

    payload = record.model_dump(exclude={"confirmed"})
    gate = require_human_confirmation(
        confirmed=record.confirmed,
        action_name="record_inbody_assessment",
        summary=f"Registrar nuevo escaneo InBody del {record.test_date} (Peso {record.weight_kg} kg, MME {record.skeletal_muscle_mass_kg} kg)",
        preview_payload=payload,
    )
    if gate is not None:
        return gate

    get_memory_store().upsert_inbody_record(record.test_date, payload)
    return ToolSuccessResponse(
        message=f"InBody record for {record.test_date} saved successfully.",
        data=payload,
    ).model_dump()


@trace_and_audit("get_inbody_progress_dashboard")
def get_inbody_progress_dashboard() -> dict[str, Any]:
    """Compute longitudinal InBody progress metrics across all recorded sessions.

    Compares the latest InBody session against both the previous session and the
    initial baseline, returning per-metric deltas, trend status, and session history
    for rendering a progress dashboard.

    Returns:
        Dictionary with `sessions_count`, `baseline_date`, `latest_date`,
        `metric_progress` list, and `history` series.
    """
    records = _seed_synthetic_inbody_if_empty()
    if not records:
        return ToolErrorResponse(
            error_code="NO_INBODY_RECORDS",
            message="No InBody assessments found in persistent storage.",
            recovery_instructions=(
                "Ask the user to provide their latest InBody results and call "
                "record_inbody_assessment first."
            ),
        ).model_dump()

    baseline = records[0]
    previous = records[-2] if len(records) >= 2 else None
    latest = records[-1]

    deltas: list[dict[str, Any]] = []
    for key, label, unit, ref_range, direction in _INBODY_SPECS:
        curr_val = float(latest[key])
        base_val = float(baseline[key])
        prev_val = float(previous[key]) if previous else None

        delta_prev = round(curr_val - prev_val, 2) if prev_val is not None else None
        delta_base = round(curr_val - base_val, 2)

        if delta_base == 0:
            status = "Sin cambio"
        elif (direction == "lower" and delta_base < 0) or (
            direction == "higher" and delta_base > 0
        ):
            status = "Mejorando"
        else:
            status = "Atención"

        deltas.append(
            InBodyDelta(
                metric=label,
                unit=unit,
                previous=prev_val,
                current=curr_val,
                delta_vs_previous=delta_prev,
                baseline=base_val,
                delta_vs_baseline=delta_base,
                reference_range=ref_range,
                status=status,
            ).model_dump()
        )

    return ToolSuccessResponse(
        message=f"Computed InBody progress across {len(records)} sessions.",
        data={
            "sessions_count": len(records),
            "baseline_date": baseline["test_date"],
            "previous_date": previous["test_date"] if previous else None,
            "latest_date": latest["test_date"],
            "metric_progress": deltas,
            "history": records,
        },
    ).model_dump()
