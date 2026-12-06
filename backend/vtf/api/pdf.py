"""A short ReportLab report of one run: the five questions, tables and an accuracy chart."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.graphics.charts.barcharts import HorizontalBarChart
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _pct(value: float | None) -> str:
    return "-" if value is None else f"{round(100 * value)}%"


def _table(rows: list[list[str]]) -> Table:
    table = Table(rows, hAlign="LEFT", repeatRows=1)
    table.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8),
        ("FONT", (0, 1), (-1, -1), "Helvetica", 8),
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.black),
        ("LINEBELOW", (0, 1), (-1, -1), 0.2, colors.lightgrey),
    ]))
    return table


def _accuracy_chart(rows: list[dict]) -> Drawing:
    rows = [r for r in rows if r["n"] and not r["partial"]]
    height = 24 * len(rows) + 30
    drawing = Drawing(480, height)
    chart = HorizontalBarChart()
    chart.x, chart.y, chart.width, chart.height = 170, 20, 280, height - 30
    chart.data = [[100 * r["accuracy"] for r in reversed(rows)]]
    chart.categoryAxis.categoryNames = [
        f"{r['family']}: {r['model_label']} (n={r['n']})" for r in reversed(rows)]
    chart.categoryAxis.labels.fontSize = 7
    chart.valueAxis.valueMin, chart.valueAxis.valueMax = 0, 100  # bars start at zero
    chart.valueAxis.valueStep = 20
    chart.bars[0].fillColor = colors.HexColor("#3b6ea8")
    drawing.add(chart)
    return drawing


def _section_table(section: dict) -> Table | None:
    rows = section["rows"]
    if not rows:
        return None
    if section["id"] == "accuracy":
        return _table([["Family", "Model", "Correct", "Accuracy", "95% interval", "Failed calls"]]
                      + [[r["family"], r["model_label"] + (" (partial)" if r["partial"] else ""),
                          f"{r['k']}/{r['n']}", _pct(r["accuracy"]),
                          f"{_pct(r['ci_low'])} to {_pct(r['ci_high'])}", str(r["api_errors"])]
                         for r in rows])
    if section["id"] == "factors":
        return _table([["Family", "Model", "Visual change", "Pairs", "Change", "p (Holm)"]]
                      + [[r["family"], r["model_label"], r["factor_label"], str(r["n_pairs"]),
                          f"{round(100 * r['delta'])} points", f"{r['p_holm']:.3g}"]
                         for r in rows])
    if section["id"] == "breakpoints":
        return _table([["Breakpoint", "Model", "Correct", "Threshold", "Status"]]
                      + [[r["knob_label"], r["model_label"], f"{r['correct']}/{r['trials']}",
                          "-" if r["threshold"] is None else f"{round(r['threshold'], 1):g}",
                          r["status"]]
                         for r in rows])
    return None


def _card_story(data: dict, styles) -> list:
    """The reliability cards, one block per model, after the five questions."""
    body = styles["BodyText"]
    out: list = [PageBreak(), Paragraph("Model reliability cards", styles["Heading1"]),
                 Paragraph(escape(data["rules"]["text"]), body)]
    for card in data["cards"]:
        partial = " (partial: too few answers to compare)" if card["partial"] else ""
        out.append(Paragraph(escape(card["label"]) + partial, styles["Heading2"]))
        for title, key in (("Use it for", "use_for"), ("Avoid", "avoid"), ("Mixed", "mixed"),
                           ("Not rated (too few questions)", "not_rated")):
            if card[key]:
                out.append(Paragraph(f"<b>{title}</b>", body))
                out += [Paragraph("• " + escape(s["text"]), body) for s in card[key]]
        if card["seeing"]:
            out.append(Paragraph("<b>Seeing or thinking</b>: " + escape(card["seeing"]["text"]), body))
        for b in card["breakpoints"]:
            note = " Value labels were shown, so it may have read the numbers."                 if b["may_read_numbers"] else ""
            out.append(Paragraph("• " + escape(b["text"] + "." + note), body))
        for key, label in (("controls", "Very easy control questions passed"),
                           ("invents_answers", "Made up an answer to an unanswerable chart question")):
            if c := card[key]:
                out.append(Paragraph(f"{label}: {c['k']} of {c['n']} (95% range "
                                     f"{_pct(c['ci_low'])} to {_pct(c['ci_high'])}).", body))
        out.append(Paragraph(f"Failed calls, never counted as wrong: {card['failed_calls']}.", body))
    return out


def write_report(summary: dict, path: Path, cards: dict | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()
    story: list = [
        Paragraph(f"Visual Task Factory: {escape(summary['name'])}", styles["Title"]),
        Paragraph(f"Run {escape(summary['run'])}, made {datetime.now(UTC):%d %b %Y %H:%M} UTC. "
                  "Intervals are 95%. Failed calls are never counted as wrong answers.",
                  styles["BodyText"]),
    ]
    for section in summary["sections"]:
        story.append(Paragraph(escape(section["title"]), styles["Heading2"]))
        story += [Paragraph(escape(line), styles["BodyText"]) for line in section["answers"]]
        story += [Paragraph(f"<i>{escape(note)}</i>", styles["BodyText"])
                  for note in section["notes"]]
        if section["id"] == "accuracy" and any(r["n"] and not r["partial"]
                                               for r in section["rows"]):
            story.append(_accuracy_chart(section["rows"]))
        if (table := _section_table(section)) is not None:
            story += [Spacer(1, 6), table]
    if cards and cards["cards"]:
        story += _card_story(cards, styles)
    SimpleDocTemplate(str(path), pagesize=A4, title=f"VTF {summary['run']}").build(story)
    return path
