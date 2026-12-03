"""Export the results as CSV (for spreadsheets) or a printable HTML report."""

import csv
import html
import io
from datetime import datetime

from . import views


def _safe_cell(value):
    """Stop a file name such as '=cmd' being run as a spreadsheet formula."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


def to_csv(analysis, decisions):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["Rank", "File A", "File B", "Similarity %", "A found in B %",
                     "B found in A %", "Passages", "Verdict", "Reviewer decision", "Note"])
    for rank, pair in enumerate(analysis.pairs, start=1):
        row = views.pair_row(analysis, pair, decisions)
        writer.writerow([_safe_cell(v) for v in (
            rank, row["nameA"], row["nameB"], row["score"], row["coverA"], row["coverB"],
            row["passages"], row["label"], row["decision"].get("status", ""),
            row["decision"].get("note", ""))])
    return out.getvalue()


def _marked(pieces):
    out = []
    for piece in pieces:
        text = html.escape(piece["text"])
        if "passage" in piece:
            kind = "exact" if piece["exact"] else "reworded"
            out.append('<mark class="%s"><sup>%d</sup>%s</mark>' % (kind, piece["passage"], text))
        else:
            out.append(text)
    return "".join(out)


def to_html(analysis, decisions, threshold=0.4):
    e = html.escape
    data = views.summary(analysis, threshold, decisions)
    parts = ["""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>TraceLens report</title>
<style>body{font:14px/1.5 system-ui,sans-serif;margin:24px;color:#17232b}
table{border-collapse:collapse;width:100%}td,th{border:1px solid #ccd5da;padding:5px 8px;text-align:left}
.two{display:flex;gap:16px}.two>div{flex:1;border:1px solid #ccd5da;padding:10px;white-space:pre-wrap;word-break:break-word}
mark.exact{background:#ffd59a}mark.reworded{background:#a8e6dc}h2{margin-top:32px}</style></head><body>"""]
    parts.append("<h1>TraceLens similarity report</h1><p>Generated %s. Similarity is evidence for a "
                 "human reviewer, not proof of misconduct.</p>" % datetime.now().strftime("%d %b %Y %H:%M"))
    parts.append("<h2>Files</h2><table><tr><th>File</th><th>Status</th><th>Words</th><th>Original %</th></tr>")
    for doc in data["documents"]:
        original = "-" if doc["originality"] is None else doc["originality"]
        parts.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
                     % (e(doc["name"]), e(doc["note"] or "compared"), doc["words"], original))
    parts.append("</table><h2>Ranked pairs</h2><table><tr><th>#</th><th>File A</th><th>File B</th>"
                 "<th>Similarity %</th><th>Verdict</th><th>Decision</th></tr>")
    for rank, row in enumerate(data["pairs"], start=1):
        parts.append("<tr><td>%d</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s %s</td></tr>" % (
            rank, e(row["nameA"]), e(row["nameB"]), row["score"], row["label"],
            e(row["decision"].get("status", "")), e(row["decision"].get("note", ""))))
    parts.append("</table>")
    for pair in [p for p in analysis.pairs if p.verdict in ("high", "review")][:20]:
        view = views.pair_view(analysis, pair, decisions)
        parts.append("<h2>%s &harr; %s (%s%%)</h2><ul>%s</ul><div class='two'><div>%s</div><div>%s</div></div>" % (
            e(view["nameA"]), e(view["nameB"]), view["score"],
            "".join("<li>%s</li>" % e(r) for r in view["reasons"]),
            _marked(view["segmentsA"]), _marked(view["segmentsB"])))
    parts.append("</body></html>")
    return "".join(parts)
