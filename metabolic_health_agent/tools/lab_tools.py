"""Clinical laboratory panel analysis and out-of-range risk/action guidance tools."""

import json
from pathlib import Path
from typing import Any

from ..config.settings import resolve_data_file
from ..memory.store import get_memory_store
from ..observability.audit import trace_and_audit
from ..schemas.health_schemas import (
    LabMetricStatus,
    LabResultItem,
    ToolErrorResponse,
    ToolSuccessResponse,
)

_CLINICAL_KNOWLEDGE_BASE: dict[str, dict[str, Any]] = {
    "Glucosa basal": {
        "risk": (
            "Glucosa en ayunas en 100 mg/dL se ubica en el límite inferior de glucosa "
            "alterada en ayunas (100–125 mg/dL), consistente con resistencia a la insulina."
        ),
        "actions": [
            "Evitar cenas tardías altas en carbohidratos simples; respetar las porciones nocturnas del plan.",
            "Realizar caminata ligera post-cena y mantener horarios regulares de sueño.",
        ],
    },
    "HbA1c": {
        "risk": (
            "Valores entre 5.7% y 6.4% indican prediabetes y reflejan exposición "
            "prolongada a glucosa elevada en los últimos 3 meses, aumentando el riesgo "
            "de progresión a diabetes tipo 2 y daño microvascular."
        ),
        "actions": [
            "Priorizar carbohidratos con fibra y bajo índice glucémico (tortilla de maíz, avena en hojuelas, verduras en cada comida).",
            "Realizar caminata de 15–20 minutos después de la comida principal para mejorar la captación muscular de glucosa.",
            "Dar seguimiento con médico tratante y repetir HbA1c cada 3 meses.",
        ],
    },
    "Insulina 30 min": {
        "risk": (
            "Pico temprano de insulina elevado (>112 µU/mL) tras carga de glucosa indica "
            "hiperinsulinemia compensatoria y resistencia a la insulina periférica."
        ),
        "actions": [
            "Evitar azúcares simples, jugos y harinas refinadas; combinar siempre carbohidratos con proteína magra y grasa saludable.",
            "Incluir entrenamiento de fuerza 2–3 veces por semana para aumentar la sensibilidad a la insulina en masa muscular.",
        ],
    },
    "Insulina 60 min": {
        "risk": (
            "Insulina sostenidamente alta a los 60 minutos (>88 µU/mL) sugiere respuesta "
            "insulínica prolongada que favorece almacenamiento de grasa visceral."
        ),
        "actions": [
            "Respetar las porciones de proteína y grasas saludables del plan nutricional para aplanar la curva glucémica.",
            "Priorizar 7–8 horas de sueño reparador, ya que la falta de sueño empeora la resistencia a la insulina.",
        ],
    },
    "Triglicéridos": {
        "risk": (
            "Triglicéridos elevados (>=150 mg/dL) suelen acompañar a la resistencia a la "
            "insulina y aumentan el riesgo cardiometabólico y de hígado graso."
        ),
        "actions": [
            "Sustituir embutidos y grasas saturadas por grasas saludables (aguacate, nueces, almendras, pescado).",
            "Eliminar bebidas azucaradas y alcohol; revisar con tu médico si requiere seguimiento específico.",
        ],
    },
    "Colesterol HDL": {
        "risk": (
            "HDL bajo (<50 mg/dL en mujeres, <40 mg/dL en hombres) reduce la capacidad "
            "de transporte reverso de colesterol y se asocia con síndrome metabólico."
        ),
        "actions": [
            "Incorporar grasas monoinsaturadas (aguacate, aceite de oliva) y omega-3 (salmón, atún).",
            "Mantener actividad física aeróbica regular (150 min/semana).",
        ],
    },
}


def _load_or_seed_lab_panel() -> dict[str, Any] | None:
    store = get_memory_store()
    panels = store.list_lab_panels()
    if panels:
        return panels[-1]

    seed_path = resolve_data_file("lab_results.json")
    if seed_path.exists():
        panel = json.loads(seed_path.read_text(encoding="utf-8"))
        store.upsert_lab_panel(panel["panel_date"], panel)
        return panel
    return None


def _classify_item(raw: dict[str, Any]) -> LabResultItem:
    val = float(raw["value"])
    ref_min = raw.get("ref_min")
    ref_max = raw.get("ref_max")
    status = LabMetricStatus.NORMAL
    if ref_max is not None and val > float(ref_max):
        status = LabMetricStatus.HIGH
    elif ref_min is not None and val < float(ref_min):
        status = LabMetricStatus.LOW

    return LabResultItem(
        test_name=raw["test_name"],
        value=val,
        unit=raw["unit"],
        ref_min=ref_min,
        ref_max=ref_max,
        reference_label=raw["reference_label"],
        status=status,
    )


@trace_and_audit("analyze_lab_panel_out_of_range")
def analyze_lab_panel_out_of_range() -> dict[str, Any]:
    """Evaluate the latest clinical lab panel and flag every out-of-range biomarker.

    Reads the persisted (or synthetic seed) lab panel, classifies each biomarker
    against its clinical reference range, and returns a structured table plus a
    filtered list of out-of-range metrics.

    Returns:
        Dictionary with `panel_date`, `all_results` table rows, `out_of_range_results`,
        and `out_of_range_count`.
    """
    panel = _load_or_seed_lab_panel()
    if not panel:
        return ToolErrorResponse(
            error_code="NO_LAB_PANEL_FOUND",
            message="No laboratory panel found in database or synthetic data directory.",
            recovery_instructions=(
                "Ensure data/synthetic/lab_results.json exists or ask the user to "
                "provide their laboratory biomarker values."
            ),
        ).model_dump()

    classified = [_classify_item(item).model_dump() for item in panel.get("results", [])]
    out_of_range = [
        item for item in classified if item["status"] != LabMetricStatus.NORMAL.value
    ]

    return ToolSuccessResponse(
        message=(
            f"Analyzed {len(classified)} lab biomarkers from {panel['panel_date']}; "
            f"found {len(out_of_range)} out-of-range."
        ),
        data={
            "panel_date": panel["panel_date"],
            "total_tests": len(classified),
            "out_of_range_count": len(out_of_range),
            "all_results": classified,
            "out_of_range_results": out_of_range,
        },
    ).model_dump()


@trace_and_audit("get_out_of_range_risk_and_actions")
def get_out_of_range_risk_and_actions(test_names: list[str] | None = None) -> dict[str, Any]:
    """Explain clinical risks and recommended actions for out-of-range lab values.

    Args:
        test_names: Optional list of specific biomarker names to explain. If omitted,
            automatically explains all currently out-of-range biomarkers.

    Returns:
        Dictionary mapping each out-of-range biomarker to its measured value,
        reference range, clinical risk explanation, and recommended mitigation actions.
    """
    analysis = analyze_lab_panel_out_of_range()
    if analysis.get("status") == "error":
        return analysis

    out_items = analysis["data"]["out_of_range_results"]
    if test_names:
        wanted = {t.strip().lower() for t in test_names}
        out_items = [i for i in out_items if i["test_name"].lower() in wanted]

    if not out_items:
        return ToolSuccessResponse(
            message="No matching out-of-range biomarkers require risk mitigation.",
            data={"explanations": []},
        ).model_dump()

    explanations = []
    for item in out_items:
        kb = _CLINICAL_KNOWLEDGE_BASE.get(
            item["test_name"],
            {
                "risk": (
                    f"El valor de {item['test_name']} ({item['value']} {item['unit']}) "
                    f"está fuera del rango de referencia ({item['reference_label']})."
                ),
                "actions": [
                    "Comentar este resultado específico con tu médico solicitante para valoración clínica.",
                    "Mantener adherencia al plan nutricional y monitoreo periódico.",
                ],
            },
        )
        explanations.append(
            {
                "test_name": item["test_name"],
                "value": item["value"],
                "unit": item["unit"],
                "status": item["status"],
                "reference_label": item["reference_label"],
                "risk_explanation": kb["risk"],
                "recommended_actions": kb["actions"],
            }
        )

    return ToolSuccessResponse(
        message=f"Generated risk explanations for {len(explanations)} out-of-range metrics.",
        data={"panel_date": analysis["data"]["panel_date"], "explanations": explanations},
    ).model_dump()
