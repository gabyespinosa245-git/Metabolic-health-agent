"""Automated Golden Dataset Evaluation Suite for regression testing."""

import json
import tempfile
from pathlib import Path

from metabolic_health_agent.config import settings as settings_mod
from metabolic_health_agent.memory import store as store_mod
from metabolic_health_agent.tools.inbody_tools import get_inbody_progress_dashboard
from metabolic_health_agent.tools.lab_tools import (
    analyze_lab_panel_out_of_range,
    get_out_of_range_risk_and_actions,
)
from metabolic_health_agent.tools.meal_tools import generate_sunday_weekly_meal_plan

_TOOL_MAP = {
    "generate_sunday_weekly_meal_plan": generate_sunday_weekly_meal_plan,
    "get_inbody_progress_dashboard": get_inbody_progress_dashboard,
    "analyze_lab_panel_out_of_range": analyze_lab_panel_out_of_range,
    "get_out_of_range_risk_and_actions": get_out_of_range_risk_and_actions,
}


def run_evaluation() -> int:
    """Execute all golden dataset cases and print summary score."""
    repo_root = Path(__file__).resolve().parents[1]
    dataset = json.loads((repo_root / "evals" / "golden_dataset.json").read_text(encoding="utf-8"))

    with tempfile.TemporaryDirectory() as tmp:
        import os

        os.environ["DATABASE_PATH"] = str(Path(tmp) / "eval.db")
        os.environ["SYNTHETIC_DATA_DIR"] = str(repo_root / "data" / "synthetic")
        os.environ["TRACE_EXPORT_MODE"] = "none"
        settings_mod.get_settings.cache_clear()
        store_mod._DEFAULT_STORE = None

        passed = 0
        for case in dataset:
            fn = _TOOL_MAP[case["input"]["tool"]]
            res = fn(**case["input"]["args"])
            exp = case["expected"]

            ok = res.get("status") == exp["status"]
            if "error_code" in exp:
                ok = ok and res.get("error_code") == exp["error_code"]
            if "days_count" in exp:
                ok = ok and len(res.get("preview", {}).get("days", [])) == exp["days_count"]
            if "min_sessions" in exp:
                ok = ok and res.get("data", {}).get("sessions_count", 0) >= exp["min_sessions"]
            if "out_of_range_count" in exp:
                ok = ok and res.get("data", {}).get("out_of_range_count") == exp["out_of_range_count"]
            if "min_explanations" in exp:
                ok = ok and len(res.get("data", {}).get("explanations", [])) >= exp["min_explanations"]

            status_label = "PASS" if ok else "FAIL"
            print(f"[{status_label}] {case['id']} ({case['category']})")
            if ok:
                passed += 1

        print(f"\nEvaluation Summary: {passed}/{len(dataset)} cases passed.")
        return 0 if passed == len(dataset) else 1


if __name__ == "__main__":
    raise SystemExit(run_evaluation())
