#!/usr/bin/env python3
"""Build Markdown and PDF capability reports from a redacted audit evidence ledger."""

from __future__ import annotations

import argparse
import html
import json
import os
import sys
from pathlib import Path
from typing import Any


REQUIRED_TOP_LEVEL = {
    "meta", "executive_summary", "architecture", "features", "combinations",
    "runbook", "coverage", "risks", "limitations", "evidence",
}


def clean(value: Any) -> str:
    """Return safe, compact text for report cells."""
    if value is None:
        return "-"
    if isinstance(value, list):
        return ", ".join(clean(item) for item in value) or "-"
    if isinstance(value, dict):
        return "; ".join(f"{key}: {clean(item)}" for key, item in value.items())
    return str(value).replace("\x00", "").strip() or "-"


def validate(data: dict[str, Any]) -> list[str]:
    errors = []
    missing = sorted(REQUIRED_TOP_LEVEL - set(data))
    if missing:
        errors.append("missing top-level fields: " + ", ".join(missing))
    if not isinstance(data.get("meta", {}), dict):
        errors.append("meta must be an object")
    else:
        for key in ("project_name", "root", "audit_mode"):
            if not data["meta"].get(key):
                errors.append(f"meta.{key} is required")
    for key in ("executive_summary", "features", "combinations", "runbook", "risks", "limitations", "evidence"):
        if key in data and not isinstance(data[key], list):
            errors.append(f"{key} must be a list")
    if "architecture" in data and not isinstance(data["architecture"], dict):
        errors.append("architecture must be an object")
    if "coverage" in data and not isinstance(data["coverage"], dict):
        errors.append("coverage must be an object")
    ids = [clean(item.get("id")) for item in data.get("evidence", []) if isinstance(item, dict)]
    if len(ids) != len(set(ids)):
        errors.append("evidence IDs must be unique")
    return errors


def bullet_lines(values: Any) -> list[str]:
    if not isinstance(values, list) or not values:
        return ["- Not recorded"]
    return [f"- {clean(value)}" for value in values]


def markdown_table(headers: list[str], rows: list[list[Any]]) -> list[str]:
    output = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows or [["Not recorded"] + [""] * (len(headers) - 1)]:
        output.append("| " + " | ".join(clean(cell).replace("|", "\\|").replace("\n", "<br>") for cell in row) + " |")
    return output


def build_markdown(data: dict[str, Any]) -> str:
    meta = data["meta"]
    architecture = data["architecture"]
    coverage = data["coverage"]
    out = [
        f"# {clean(meta['project_name'])} - Capability Audit Report", "",
        "## Audit envelope", "",
        f"- Root: `{clean(meta['root'])}`", f"- Snapshot: {clean(meta.get('snapshot'))}",
        f"- Started: {clean(meta.get('started_at'))}", f"- Completed: {clean(meta.get('completed_at'))}",
        f"- Mode: {clean(meta['audit_mode'])}", "",
        "## Executive summary", "", *bullet_lines(data["executive_summary"]), "",
        "## Architecture", "", clean(architecture.get("overview")), "",
        "### Components", "",
        *markdown_table(["Component", "Responsibility", "Evidence"], [[item.get("name"), item.get("responsibility"), item.get("evidence")] for item in architecture.get("components", [])]), "",
        "### Entrypoints", "",
        *markdown_table(["Name", "Kind", "Location", "Evidence"], [[item.get("name"), item.get("kind"), item.get("location"), item.get("evidence")] for item in architecture.get("entrypoints", [])]), "",
        "### Data flows", "",
        *markdown_table(["Flow", "Path", "Evidence"], [[item.get("name"), item.get("path"), item.get("evidence")] for item in architecture.get("data_flows", [])]), "",
        "## Feature matrix", "",
        *markdown_table(["ID", "Feature", "Status", "Confidence", "Trigger", "Dependencies", "Evidence"], [[item.get("id"), item.get("name"), item.get("status"), item.get("confidence"), item.get("trigger"), item.get("dependencies"), item.get("evidence")] for item in data["features"]]), "",
        "## Feature combinations", "",
        *markdown_table(["Scenario", "Components", "Status", "Confidence", "Result", "Evidence"], [[item.get("name"), item.get("components"), item.get("status"), item.get("confidence"), item.get("result"), item.get("evidence")] for item in data["combinations"]]), "",
        "## Local runbook and validation ledger", "",
        *markdown_table(["Step", "Command", "Status", "Notes"], [[item.get("step"), item.get("command"), item.get("status"), item.get("notes")] for item in data["runbook"]]), "",
        "## Coverage", "",
        f"- Discovered: {clean(coverage.get('discovered'))}", f"- Observed: {clean(coverage.get('observed'))}", f"- Unverified: {clean(coverage.get('unverified'))}",
        *bullet_lines(coverage.get("reasons")), "",
        "## Risks", "",
        *markdown_table(["Severity", "Risk", "Detail", "Recommendation", "Evidence"], [[item.get("severity"), item.get("title"), item.get("detail"), item.get("recommendation"), item.get("evidence")] for item in data["risks"]]), "",
        "## Limitations", "", *bullet_lines(data["limitations"]), "",
        "## Evidence index", "",
        *markdown_table(["ID", "Type", "Claim", "Source", "Status", "Redacted excerpt"], [[item.get("id"), item.get("type"), item.get("claim"), item.get("source"), item.get("status"), item.get("excerpt")] for item in data["evidence"]]), "",
    ]
    return "\n".join(out)


def build_pdf(data: dict[str, Any], output: Path) -> None:
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.cidfonts import UnicodeCIDFont
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ImportError as exc:
        raise RuntimeError("reportlab is required; use the Codex bundled workspace Python or install reportlab") from exc

    # Prefer an embedded Windows CJK font. This keeps Traditional Chinese text
    # readable in PDF viewers that do not ship Adobe CMap resources.
    font_path = Path(os.environ.get("PROJECT_AUDIT_FONT", r"C:\Windows\Fonts\msjh.ttc"))
    if font_path.is_file():
        pdfmetrics.registerFont(TTFont("AuditUnicode", str(font_path), subfontIndex=0))
        font = "AuditUnicode"
    else:
        pdfmetrics.registerFont(UnicodeCIDFont("MSung-Light"))
        font = "MSung-Light"
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="AuditTitle", parent=styles["Title"], fontName=font, fontSize=19, leading=25, alignment=TA_CENTER, spaceAfter=10))
    styles.add(ParagraphStyle(name="AuditH1", parent=styles["Heading1"], fontName=font, fontSize=14, leading=19, textColor=colors.HexColor("#17365D"), spaceBefore=12, spaceAfter=6, keepWithNext=True))
    styles.add(ParagraphStyle(name="AuditH2", parent=styles["Heading2"], fontName=font, fontSize=11, leading=15, textColor=colors.HexColor("#1F4E79"), spaceBefore=8, spaceAfter=4))
    styles.add(ParagraphStyle(name="AuditBody", parent=styles["BodyText"], fontName=font, fontSize=8.5, leading=12, spaceAfter=4))
    styles.add(ParagraphStyle(name="AuditSmall", parent=styles["BodyText"], fontName=font, fontSize=7, leading=9))

    def para(value: Any, style: str = "AuditBody") -> Paragraph:
        text = html.escape(clean(value)).replace("\n", "<br/>")
        return Paragraph(text, styles[style])

    def section(title: str) -> list[Any]:
        return [Spacer(1, 3), para(title, "AuditH1")]

    def table(headers: list[str], rows: list[list[Any]], widths: list[float] | None = None) -> Table:
        raw_rows = rows or [["Not recorded"] + [""] * (len(headers) - 1)]
        body = [[para(head, "AuditSmall") for head in headers]]
        body.extend([[para(value, "AuditSmall") for value in row] for row in raw_rows])
        result = Table(body, colWidths=widths, repeatRows=1, hAlign="LEFT")
        result.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#D9EAF7")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#17365D")),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#A6A6A6")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F7FBFF")]),
        ]))
        return result

    story: list[Any] = []
    meta = data["meta"]
    architecture = data["architecture"]
    coverage = data["coverage"]
    story += [para(f"{clean(meta['project_name'])} - Capability Audit Report", "AuditTitle")]
    story += [para(f"Root: {clean(meta['root'])}"), para(f"Snapshot: {clean(meta.get('snapshot'))}"), para(f"Audit mode: {clean(meta['audit_mode'])}"), para(f"Started: {clean(meta.get('started_at'))} | Completed: {clean(meta.get('completed_at'))}")]
    story += section("Executive summary")
    story += [para(f"- {item}") for item in (data["executive_summary"] or ["Not recorded"])]
    story += section("Architecture") + [para(architecture.get("overview"))]
    story += [para("Components", "AuditH2"), table(["Component", "Responsibility", "Evidence"], [[item.get("name"), item.get("responsibility"), item.get("evidence")] for item in architecture.get("components", [])], [44*mm, 105*mm, 30*mm])]
    story += [Spacer(1, 5), para("Entrypoints", "AuditH2"), table(["Name", "Kind", "Location", "Evidence"], [[item.get("name"), item.get("kind"), item.get("location"), item.get("evidence")] for item in architecture.get("entrypoints", [])], [32*mm, 25*mm, 82*mm, 40*mm])]
    story += [Spacer(1, 5), para("Data flows", "AuditH2"), table(["Flow", "Path", "Evidence"], [[item.get("name"), item.get("path"), item.get("evidence")] for item in architecture.get("data_flows", [])], [42*mm, 107*mm, 30*mm])]
    story += section("Feature matrix") + [table(["ID", "Feature", "Status", "Confidence", "Trigger", "Dependencies", "Evidence"], [[item.get("id"), item.get("name"), item.get("status"), item.get("confidence"), item.get("trigger"), item.get("dependencies"), item.get("evidence")] for item in data["features"]], [14*mm, 30*mm, 20*mm, 22*mm, 35*mm, 32*mm, 26*mm])]
    story += section("Feature combinations") + [table(["Scenario", "Components", "Status", "Confidence", "Result", "Evidence"], [[item.get("name"), item.get("components"), item.get("status"), item.get("confidence"), item.get("result"), item.get("evidence")] for item in data["combinations"]], [32*mm, 30*mm, 20*mm, 22*mm, 47*mm, 28*mm])]
    story += section("Local runbook and validation ledger") + [table(["Step", "Command", "Status", "Notes"], [[item.get("step"), item.get("command"), item.get("status"), item.get("notes")] for item in data["runbook"]], [37*mm, 65*mm, 25*mm, 52*mm])]
    story += section("Coverage") + [para(f"Discovered: {clean(coverage.get('discovered'))} | Observed: {clean(coverage.get('observed'))} | Unverified: {clean(coverage.get('unverified'))}")]
    story += [para(f"- {item}") for item in (coverage.get("reasons") or ["No additional coverage caveats recorded."])]
    story += section("Risks") + [table(["Severity", "Risk", "Detail", "Recommendation", "Evidence"], [[item.get("severity"), item.get("title"), item.get("detail"), item.get("recommendation"), item.get("evidence")] for item in data["risks"]], [20*mm, 34*mm, 52*mm, 50*mm, 23*mm])]
    story += section("Limitations") + [para(f"- {item}") for item in (data["limitations"] or ["Not recorded"])]
    story += section("Evidence index") + [table(["ID", "Type", "Claim", "Source", "Status", "Redacted excerpt"], [[item.get("id"), item.get("type"), item.get("claim"), item.get("source"), item.get("status"), item.get("excerpt")] for item in data["evidence"]], [15*mm, 20*mm, 43*mm, 40*mm, 22*mm, 39*mm])]

    def page_number(canvas: Any, doc: Any) -> None:
        canvas.saveState()
        canvas.setFont(font, 7)
        canvas.setFillColor(colors.HexColor("#666666"))
        canvas.drawString(18 * mm, 12 * mm, "Project Capability Audit - evidence-backed report")
        canvas.drawRightString(192 * mm, 12 * mm, f"Page {doc.page}")
        canvas.restoreState()

    output.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(output), pagesize=A4, leftMargin=16*mm, rightMargin=16*mm, topMargin=16*mm, bottomMargin=20*mm, title=f"{clean(meta['project_name'])} capability audit")
    doc.build(story, onFirstPage=page_number, onLaterPages=page_number)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="Path to audit_evidence.json")
    parser.add_argument("--output", required=True, type=Path, help="Final PDF path")
    parser.add_argument("--markdown-output", type=Path, help="Markdown path; defaults beside the PDF")
    args = parser.parse_args()
    try:
        data = json.loads(args.input.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Cannot read audit ledger: {exc}", file=sys.stderr)
        return 2
    errors = validate(data)
    if errors:
        print("Invalid audit ledger:\n- " + "\n- ".join(errors), file=sys.stderr)
        return 2
    markdown_output = args.markdown_output or args.output.with_suffix(".md")
    markdown_output.parent.mkdir(parents=True, exist_ok=True)
    markdown_output.write_text(build_markdown(data), encoding="utf-8")
    try:
        build_pdf(data, args.output)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 3
    print(f"Created Markdown: {markdown_output}")
    print(f"Created PDF: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
