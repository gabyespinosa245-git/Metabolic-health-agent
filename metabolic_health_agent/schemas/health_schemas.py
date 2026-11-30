"""Explicit Pydantic JSON schemas for nutritionist equivalencies, InBody, and lab panels."""

from enum import Enum
from typing import Any
from pydantic import BaseModel, Field, field_validator


class DayModality(str, Enum):
    """Nutritionist plan daily modality."""

    NORMAL = "cena_normal"
    YOGURT = "cena_yogurt"


class MealPlanRequest(BaseModel):
    """Input schema for generating a Sunday-to-Saturday weekly meal plan."""

    week_start_date: str = Field(
        ...,
        description="ISO date (YYYY-MM-DD) of the Sunday starting the weekly menu.",
        pattern=r"^\d{4}-\d{2}-\d{2}$",
    )
    yogurt_days: list[str] = Field(
        default_factory=lambda: ["Martes", "Jueves", "Sábado"],
        description="Days of the week assigned to Cena Yogurt modality.",
    )
    exclude_ingredients: list[str] = Field(
        default_factory=list,
        description="Optional ingredients to exclude (e.g., 'salchicha', 'surimi').",
    )
    prioritize_lean_protein: bool = Field(
        default=True,
        description="Prioritize natural lean proteins to improve visceral fat and muscle mass.",
    )
    confirmed: bool = Field(
        default=False,
        description="HITL confirmation flag. Must be True to persist the plan to the database.",
    )


class DayPlan(BaseModel):
    """Structured daily meal plan following exact nutritionist equivalencies."""

    day_name: str
    modality: DayModality
    breakfast: str
    morning_snack: str
    lunch: str
    afternoon_snack: str
    dinner: str


class InBodyRecordInput(BaseModel):
    """Strict schema for recording a new InBody body composition assessment."""

    test_date: str = Field(
        ...,
        description="ISO date (YYYY-MM-DD) of the InBody measurement.",
        pattern=r"^\d{4}-\d{2}-\d{2}$",
    )
    weight_kg: float = Field(..., gt=25.0, lt=300.0, description="Total body weight in kg.")
    skeletal_muscle_mass_kg: float = Field(
        ..., gt=5.0, lt=120.0, description="Skeletal muscle mass (MME) in kg."
    )
    body_fat_mass_kg: float = Field(
        ..., gt=2.0, lt=180.0, description="Body fat mass in kg."
    )
    body_fat_percent: float = Field(
        ..., gt=3.0, lt=70.0, description="Body fat percentage (PGC %)."
    )
    visceral_fat_level: int = Field(
        ..., ge=1, le=30, description="InBody visceral fat level (target 1-9)."
    )
    waist_hip_ratio: float = Field(
        ..., gt=0.5, lt=1.5, description="Waist-to-hip ratio (target 0.75-0.85)."
    )
    total_body_water_l: float = Field(
        ..., gt=10.0, lt=90.0, description="Total body water in liters."
    )
    basal_metabolic_rate_kcal: int = Field(
        ..., gt=600, lt=4000, description="Basal metabolic rate in kcal."
    )
    inbody_score: int = Field(..., ge=1, le=120, description="Overall InBody score.")
    confirmed: bool = Field(
        default=False,
        description="HITL confirmation flag. Must be True to persist the new InBody record.",
    )


class InBodyDelta(BaseModel):
    """Computed delta for a single InBody metric."""

    metric: str
    unit: str
    previous: float | None
    current: float
    delta_vs_previous: float | None
    baseline: float | None
    delta_vs_baseline: float | None
    reference_range: str
    status: str


class LabMetricStatus(str, Enum):
    """Clinical range status for a laboratory biomarker."""

    NORMAL = "NORMAL"
    BORDERLINE = "BORDERLINE"
    HIGH = "HIGH"
    LOW = "LOW"


class LabResultItem(BaseModel):
    """Single clinical laboratory biomarker measurement."""

    test_name: str = Field(..., description="Standardized name of the biomarker.")
    value: float = Field(..., description="Measured numeric value.")
    unit: str = Field(..., description="Measurement unit (e.g., '%', 'mg/dL', 'µU/mL').")
    ref_min: float | None = Field(default=None, description="Lower reference limit.")
    ref_max: float | None = Field(default=None, description="Upper reference limit.")
    reference_label: str = Field(..., description="Human-readable reference range.")
    status: LabMetricStatus = Field(default=LabMetricStatus.NORMAL)


class ToolSuccessResponse(BaseModel):
    """Standardized tool success envelope."""

    status: str = "success"
    message: str
    data: dict[str, Any]


class ToolErrorResponse(BaseModel):
    """Guided error response providing recovery instructions back to the LLM."""

    status: str = "error"
    error_code: str
    message: str
    recovery_instructions: str
    details: dict[str, Any] = Field(default_factory=dict)

    @field_validator("recovery_instructions")
    @classmethod
    def _ensure_non_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("recovery_instructions must not be empty")
        return value
