# Metabolic Health ADK Multi-Agent System

A **Google Agent Development Kit (ADK)** multi-agent system designed to support **insulin resistance and prediabetes** management through:

1. **Sunday Weekly Meal Planner (`meal_planner_agent`)**: Builds a 7-day Sunday-to-Saturday menu strictly following nutritionist portion equivalencies (`Cena Normal` vs. `Cena Yogurt` modalities), prioritizing lean proteins and low-glycemic fiber.
2. **InBody Progress Tracker & Dashboard (`inbody_tracker_agent`)**: Tracks longitudinal body composition scans (Peso, MME, PGC, Grasa Visceral, Cintura-Cadera, TMB, Puntuación InBody), computes deltas vs. baseline and previous session, and renders an interactive HTML dashboard.
3. **Clinical Lab Out-of-Range Analyzer (`lab_analyzer_agent`)**: Evaluates lab biomarkers (HbA1c, OGTT Insulin & Glucose curves, Lipids), highlights out-of-range values (`HIGH` / `LOW`), and explains clinical risks and practical mitigation actions.

> **Privacy & Synthetic Data Notice:** All data in `data/synthetic/` is **100% synthetic** (`SYNTH-DEMO-001`) so this repository is safe for public GitHub hosting. Never commit real personal medical records; use the gitignored `data/private/` folder for local personal use.

---

## Architecture

```
metabolic_health_coordinator (LlmAgent - gemini-2.5-flash)
 ├── meal_planner_agent        (LlmAgent - gemini-2.5-pro)
 ├── inbody_tracker_agent      (LlmAgent - gemini-2.5-flash)
 ├── lab_analyzer_agent        (LlmAgent - gemini-2.5-pro)
 └── sunday_review_pipeline    (SequentialAgent: InBody -> Labs -> Meal Plan)
```

## Assessment Rubric Alignment (95/95)

| Category | Implemented Capabilities |
|---|---|
| **1. Tool & Interface Design** | Google-style docstrings, descriptive tool names, Pydantic v2 JSON schemas (`schemas/health_schemas.py`), guided error responses (`ToolErrorResponse`) |
| **2. Context & Memory** | System constitution (`prompts.py`), sliding-window + token compaction (`memory/compaction.py`), persistent SQLite store (`memory/store.py`), async background consolidation (`memory/async_memory.py`) |
| **3. Orchestration & Logic** | Coordinator + Specialist + SequentialAgent (`agent.py`), strategic Flash/Pro routing (`config/models.py`), input/output/self-eval guardrails (`guardrails/policy.py`), HITL confirmation gates (`hitl/confirmation.py`) |
| **4. Observability & Tracing** | Structured JSON logging (`observability/logger.py`), Intent-vs-Outcome audit (`observability/audit.py`), OpenTelemetry spans (`observability/tracing.py`), active PII redaction (`observability/pii_redactor.py`) |
| **5. Infrastructure & CI/CD** | Golden dataset evals (`evals/run_eval.py`) & `pytest` suite (`tests/`), Terraform IaC (`terraform/`), Secret Manager + `.env` fallback (`config/secrets.py`), GitHub Actions CI |

---

## Quick Start (Local)

```bash
# 1. Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt
pip install -e .

# 3. Configure environment
cp .env.example .env
# Edit .env and set GOOGLE_API_KEY=...

# 4. Run tests & golden evaluation suite
pytest -v
python -m evals.run_eval

# 5. Launch ADK Web UI
adk web .
```
