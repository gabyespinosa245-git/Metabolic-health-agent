"""Interactive HTML dashboard generator for InBody progress and lab out-of-range views."""

import html
from pathlib import Path
from typing import Any

from ..config.settings import get_settings
from ..observability.audit import trace_and_audit
from ..schemas.health_schemas import ToolErrorResponse, ToolSuccessResponse
from .inbody_tools import get_inbody_progress_dashboard
from .lab_tools import analyze_lab_panel_out_of_range


@trace_and_audit("render_metabolic_dashboard_html")
def render_metabolic_dashboard_html(output_filename: str = "metabolic_dashboard.html") -> dict[str, Any]:
    """Render an interactive standalone HTML dashboard for InBody progress and lab results.

    Combines longitudinal InBody metrics, progress status badges, and the clinical lab
    out-of-range table into a self-contained responsive HTML file.

    Args:
        output_filename: File name inside the configured output directory.

    Returns:
        Dictionary with the generated HTML file path and summary counts.
    """
    inbody_res = get_inbody_progress_dashboard()
    if inbody_res.get("status") == "error":
        return inbody_res

    lab_res = analyze_lab_panel_out_of_range()
    if lab_res.get("status") == "error":
        return lab_res

    inbody_data = inbody_res["data"]
    lab_data = lab_res["data"]

    inbody_rows = "\n".join(
        f"""
        <tr>
          <td>{html.escape(m['metric'])}</td>
          <td>{m['baseline']} {html.escape(m['unit'])}</td>
          <td>{m['previous'] if m['previous'] is not None else '—'}</td>
          <td><strong>{m['current']} {html.escape(m['unit'])}</strong></td>
          <td>{m['delta_vs_baseline']:+g} {html.escape(m['unit'])}</td>
          <td>{html.escape(m['reference_range'])}</td>
          <td><span class="badge badge-{ 'ok' if m['status'] == 'Mejorando' else 'warn' }">{html.escape(m['status'])}</span></td>
        </tr>
        """
        for m in inbody_data["metric_progress"]
    )

    lab_rows = "\n".join(
        f"""
        <tr class="{ 'row-alert' if item['status'] != 'NORMAL' else '' }">
          <td>{html.escape(item['test_name'])}</td>
          <td><strong>{item['value']} {html.escape(item['unit'])}</strong></td>
          <td>{html.escape(item['reference_label'])}</td>
          <td><span class="badge badge-{ 'ok' if item['status'] == 'NORMAL' else 'alert' }">{html.escape(item['status'])}</span></td>
        </tr>
        """
        for item in lab_data["all_results"]
    )

    page = f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Tablero de Salud Metabólica — InBody & Laboratorio</title>
  <style>
    body {{ font-family: system-ui, -apple-system, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 24px; }}
    .container {{ max-width: 1100px; margin: 0 auto; }}
    h1, h2 {{ color: #f8fafc; }}
    .cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; margin-bottom: 24px; }}
    .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 12px; padding: 16px; }}
    .card-label {{ font-size: 0.85rem; color: #94a3b8; }}
    .card-val {{ font-size: 1.6rem; font-weight: 700; margin-top: 4px; color: #38bdf8; }}
    table {{ width: 100%; border-collapse: collapse; background: #1e293b; border-radius: 12px; overflow: hidden; margin-bottom: 28px; }}
    th, td {{ padding: 12px 14px; text-align: left; border-bottom: 1px solid #334155; font-size: 0.92rem; }}
    th {{ background: #0f172a; color: #94a3b8; font-weight: 600; }}
    .row-alert {{ background: rgba(239, 68, 68, 0.12); }}
    .badge {{ padding: 3px 10px; border-radius: 999px; font-size: 0.78rem; font-weight: 600; }}
    .badge-ok {{ background: rgba(34, 197, 94, 0.2); color: #4ade80; }}
    .badge-warn {{ background: rgba(245, 158, 11, 0.2); color: #fbbf24; }}
    .badge-alert {{ background: rgba(239, 68, 68, 0.25); color: #f87171; }}
    .disclaimer {{ font-size: 0.85rem; color: #94a3b8; border-left: 3px solid #38bdf8; padding-left: 12px; }}
  </style>
</head>
<body>
  <div class="container">
    <h1>Tablero de Seguimiento Metabólico</h1>
    <div class="cards">
      <div class="card"><div class="card-label">Sesiones InBody</div><div class="card-val">{inbody_data['sessions_count']}</div></div>
      <div class="card"><div class="card-label">Último InBody</div><div class="card-val">{html.escape(inbody_data['latest_date'])}</div></div>
      <div class="card"><div class="card-label">Estudios de Lab</div><div class="card-val">{lab_data['total_tests']}</div></div>
      <div class="card"><div class="card-label">Valores Fuera de Rango</div><div class="card-val" style="color:#f87171;">{lab_data['out_of_range_count']}</div></div>
    </div>

    <h2>Evolución InBody ({html.escape(inbody_data['baseline_date'])} → {html.escape(inbody_data['latest_date'])})</h2>
    <table>
      <thead><tr><th>Métrica</th><th>Inicial</th><th>Anterior</th><th>Actual</th><th>Cambio Total</th><th>Referencia</th><th>Tendencia</th></tr></thead>
      <tbody>{inbody_rows}</tbody>
    </table>

    <h2>Estudios de Laboratorio ({html.escape(lab_data['panel_date'])})</h2>
    <table>
      <thead><tr><th>Estudio</th><th>Resultado</th><th>Rango de Referencia</th><th>Estatus</th></tr></thead>
      <tbody>{lab_rows}</tbody>
    </table>

    <p class="disclaimer">Aviso médico: Este tablero es de apoyo nutricional y educativo; no sustituye la interpretación ni indicaciones de tu médico o nutrióloga.</p>
  </div>
</body>
</html>"""

    try:
        out_dir = Path(get_settings().output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / output_filename
        out_path.write_text(page, encoding="utf-8")
        return ToolSuccessResponse(
            message=f"Generated interactive HTML dashboard at {out_path}.",
            data={
                "dashboard_path": str(out_path),
                "inbody_sessions": inbody_data["sessions_count"],
                "out_of_range_labs": lab_data["out_of_range_count"],
            },
        ).model_dump()
    except Exception as exc:
        return ToolErrorResponse(
            error_code="DASHBOARD_WRITE_ERROR",
            message=f"Failed to write HTML dashboard: {exc}",
            recovery_instructions="Ensure output directory is writable and retry.",
        ).model_dump()
