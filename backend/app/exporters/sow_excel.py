"""Dynamic SOW Excel — hierarchical rows, merged parent cells, BA-grade layout."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from io import BytesIO
from typing import Any
from uuid import UUID

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.models import Project

_HEADER_FILL = PatternFill("solid", fgColor="0f172a")
_HEADER_FONT = Font(bold=True, color="FFFFFF", size=11)
_TITLE_FONT = Font(bold=True, size=14, color="0f172a")
_WRAP_TOP = Alignment(wrap_text=True, vertical="top")
_WRAP_CENTER = Alignment(wrap_text=True, vertical="center")


def _sanitize_sheet_title(name: str, fallback: str = "Sheet") -> str:
    bad = r"[]:*?/\\"
    s = re.sub(rf"[{re.escape(bad)}]", "-", (name or fallback).strip()) or fallback
    return s[:31]


def _style_banner(ws: Any, text: str, last_col: int) -> None:
    if last_col <= 1:
        c = ws.cell(1, 1)
        c.value = text
        c.font = _TITLE_FONT
        c.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        ws.row_dimensions[1].height = 28
        return
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=last_col)
    c = ws.cell(1, 1)
    c.value = text
    c.font = _TITLE_FONT
    c.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 28


def _write_header_row(ws: Any, row: int, headers: list[str]) -> None:
    for i, h in enumerate(headers, start=1):
        cell = ws.cell(row, i)
        cell.value = h
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[row].height = 22


def _autosize_cols(ws: Any, max_col: int, min_w: float = 10, cap: float = 62) -> None:
    for col in range(1, max_col + 1):
        letter = get_column_letter(col)
        maxlen = min_w
        for row in range(1, min(ws.max_row, 200) + 1):
            v = ws.cell(row, col).value
            if v is None:
                continue
            s = str(v)
            maxlen = min(160, max(maxlen, len(s)))
        ws.column_dimensions[letter].width = min(cap, max(min_w, maxlen * 0.78 + 2))


def _extract_parent_and_bullets(text: str) -> tuple[str, list[str]]:
    narrative: list[str] = []
    bullets: list[str] = []
    for line in (text or "").splitlines():
        s = line.strip()
        if not s:
            continue
        if re.match(r"^[-*•]\s+", s) or re.match(r"^\d+\.\s+", s):
            bullets.append(re.sub(r"^[-*•\d.]+\s*", "", s).strip()[:2200])
        else:
            narrative.append(s)
    parent = "\n".join(narrative).strip()[:4500] or "—"
    return parent, bullets[:50]


def _write_understanding_hierarchical(ws: Any, pl: dict[str, Any], *, start_row: int = 3) -> int:
    """Sr + lens merged vertically when there are bullet children; col3 = summary, col4 = detail lines."""
    headers = ["Sr. No.", "Lens / source", "Analyst insight (summary)", "Detail line"]
    _style_banner(ws, "Understanding — requirements pack first, then SOW", len(headers))
    _write_header_row(ws, start_row - 1, headers)
    r = start_row
    sr = 1
    urows = pl.get("understanding_rows") or []
    if not isinstance(urows, list):
        urows = []
    for ur in urows:
        if not isinstance(ur, dict):
            continue
        lens = str(ur.get("lens") or "Analysis")[:220]
        ins = str(ur.get("insight") or "")
        if not ins.strip():
            continue
        parent, bullets = _extract_parent_and_bullets(ins)
        rp = r
        ws.cell(r, 1).value = sr
        ws.cell(r, 2).value = lens
        ws.cell(r, 3).value = parent
        ws.cell(r, 4).value = "—" if not bullets else "(detail rows →)"
        for c in range(1, 5):
            ws.cell(r, c).alignment = _WRAP_TOP
        r += 1
        for b in bullets:
            ws.cell(r, 1).value = ""
            ws.cell(r, 2).value = ""
            ws.cell(r, 3).value = ""
            ws.cell(r, 4).value = b
            for c in range(1, 5):
                ws.cell(r, c).alignment = _WRAP_TOP
            r += 1
        if bullets:
            end = r - 1
            ws.merge_cells(start_row=rp, start_column=1, end_row=end, end_column=1)
            ws.merge_cells(start_row=rp, start_column=2, end_row=end, end_column=2)
            for rr in range(rp, end + 1):
                ws.cell(rr, 1).alignment = _WRAP_CENTER
                ws.cell(rr, 2).alignment = _WRAP_CENTER
        sr += 1
    if r == start_row:
        ws.cell(r, 1).value = 1
        ws.cell(r, 2).value = "—"
        ws.cell(r, 3).value = "No understanding rows — add requirements and regenerate."
        ws.cell(r, 4).value = "—"
        r += 1
    _autosize_cols(ws, 4)
    return r


def _write_admin_hierarchical(ws: Any, adm: list[Any], *, start_row: int = 3) -> None:
    headers = [
        "Sr.",
        "Module",
        "Backend scope (summary)",
        "Detail (settings / jobs / bullets)",
        "Integrations",
        "Notes",
    ]
    _style_banner(ws, "Admin & backend — merged Sr/Module/Integrations/Notes; bullets in detail column", len(headers))
    _write_header_row(ws, start_row - 1, headers)
    r = start_row
    idx = 1
    for x in adm or []:
        if not isinstance(x, dict):
            continue
        mod = str(x.get("module", ""))[:400]
        bs = str(x.get("backend_scope", ""))[:4000]
        sec = str(x.get("sections_settings_jobs", ""))[:8000]
        inte = str(x.get("integrations", ""))[:2500]
        notes = str(x.get("notes", ""))[:2200]
        comb = "\n".join(filter(None, [bs, sec])).strip()
        parent, bullets = _extract_parent_and_bullets(comb if comb else sec)
        rp = r
        ws.cell(r, 1).value = idx
        ws.cell(r, 2).value = mod or "—"
        ws.cell(r, 3).value = parent
        ws.cell(r, 4).value = "—" if not bullets else "(detail ↓)"
        ws.cell(r, 5).value = inte or "—"
        ws.cell(r, 6).value = notes or "—"
        for c in range(1, 7):
            ws.cell(r, c).alignment = _WRAP_TOP
        r += 1
        for b in bullets:
            ws.cell(r, 1).value = ""
            ws.cell(r, 2).value = ""
            ws.cell(r, 3).value = ""
            ws.cell(r, 4).value = b
            ws.cell(r, 5).value = ""
            ws.cell(r, 6).value = ""
            for c in range(1, 7):
                ws.cell(r, c).alignment = _WRAP_TOP
            r += 1
        if bullets:
            end = r - 1
            for col in (1, 2, 3, 5, 6):
                ws.merge_cells(start_row=rp, start_column=col, end_row=end, end_column=col)
            for rr in range(rp, end + 1):
                for cc in (1, 2, 3, 5, 6):
                    ws.cell(rr, cc).alignment = _WRAP_CENTER
        idx += 1
    if r == start_row:
        ws.cell(r, 1).value = 1
        ws.cell(r, 2).value = "—"
        ws.cell(r, 3).value = "No admin rows in model."
        for c in range(1, 7):
            ws.cell(r, c).alignment = _WRAP_TOP
    _autosize_cols(ws, 6)


def _write_frontend_hierarchical(ws: Any, fe: list[Any], *, start_row: int = 3) -> None:
    headers = [
        "Sr.",
        "Page / surface",
        "Sections & components (summary)",
        "Detail (subsections / bullets)",
        "States / API touchpoints",
        "Notes",
    ]
    _style_banner(ws, "Frontend — merged identity columns; bullets as child rows", len(headers))
    _write_header_row(ws, start_row - 1, headers)
    r = start_row
    idx = 1
    for x in fe or []:
        if not isinstance(x, dict):
            continue
        page = str(x.get("page", ""))[:400]
        sec = str(x.get("sections_components", ""))[:8000]
        st = str(x.get("states_behaviours", ""))[:3000]
        api = str(x.get("admin_api_touchpoints", ""))[:2200]
        notes = str(x.get("notes", ""))[:2200]
        comb = "\n".join(filter(None, [sec, st, api])).strip()
        parent, bullets = _extract_parent_and_bullets(comb if comb else sec)
        rp = r
        ws.cell(r, 1).value = idx
        ws.cell(r, 2).value = page or "—"
        ws.cell(r, 3).value = parent
        ws.cell(r, 4).value = "—" if not bullets else "(detail ↓)"
        ws.cell(r, 5).value = (st or api or "—")[:4000]
        ws.cell(r, 6).value = notes or "—"
        for c in range(1, 7):
            ws.cell(r, c).alignment = _WRAP_TOP
        r += 1
        for b in bullets:
            ws.cell(r, 1).value = ""
            ws.cell(r, 2).value = ""
            ws.cell(r, 3).value = ""
            ws.cell(r, 4).value = b
            ws.cell(r, 5).value = ""
            ws.cell(r, 6).value = ""
            for c in range(1, 7):
                ws.cell(r, c).alignment = _WRAP_TOP
            r += 1
        if bullets:
            end = r - 1
            for col in (1, 2, 3, 5, 6):
                ws.merge_cells(start_row=rp, start_column=col, end_row=end, end_column=col)
            for rr in range(rp, end + 1):
                for cc in (1, 2, 3, 5, 6):
                    ws.cell(rr, cc).alignment = _WRAP_CENTER
        idx += 1
    if r == start_row:
        ws.cell(r, 1).value = 1
        ws.cell(r, 2).value = "—"
        ws.cell(r, 3).value = "No frontend rows in model."
        for c in range(1, 7):
            ws.cell(r, c).alignment = _WRAP_TOP
    _autosize_cols(ws, 6)


def _write_figma_hierarchical(ws: Any, fig: list[Any], *, start_row: int = 3) -> None:
    headers = ["Sr.", "Screen / page (Figma)", "Priority", "UX scope summary", "Wireframe / variant detail"]
    _style_banner(ws, "Figma — one row per screen; variant notes as child rows", len(headers))
    _write_header_row(ws, start_row - 1, headers)
    r = start_row
    idx = 1
    for x in fig or []:
        if not isinstance(x, dict):
            continue
        name = str(x.get("name", ""))[:400]
        pr = str(x.get("priority", ""))[:90]
        desc = str(x.get("description", ""))[:8000]
        parent, bullets = _extract_parent_and_bullets(desc)
        rp = r
        ws.cell(r, 1).value = idx
        ws.cell(r, 2).value = name or "—"
        ws.cell(r, 3).value = pr or "—"
        ws.cell(r, 4).value = parent
        ws.cell(r, 5).value = "—" if not bullets else "(variants / notes ↓)"
        for c in range(1, 6):
            ws.cell(r, c).alignment = _WRAP_TOP
        r += 1
        for b in bullets:
            ws.cell(r, 1).value = ""
            ws.cell(r, 2).value = ""
            ws.cell(r, 3).value = ""
            ws.cell(r, 4).value = ""
            ws.cell(r, 5).value = b
            for c in range(1, 6):
                ws.cell(r, c).alignment = _WRAP_TOP
            r += 1
        if bullets:
            end = r - 1
            for col in (1, 2, 3, 4):
                ws.merge_cells(start_row=rp, start_column=col, end_row=end, end_column=col)
            for rr in range(rp, end + 1):
                for cc in (1, 2, 3, 4):
                    ws.cell(rr, cc).alignment = _WRAP_CENTER
        idx += 1
    if r == start_row:
        ws.cell(r, 1).value = 1
        ws.cell(r, 2).value = "—"
        ws.cell(r, 3).value = "—"
        ws.cell(r, 4).value = "No Figma rows — enrich requirements text."
        ws.cell(r, 5).value = "—"
        r += 1
    _autosize_cols(ws, 5)


def _write_table_simple(
    ws: Any,
    *,
    banner: str,
    headers: list[str],
    rows: list[list[str | int | float | None]],
    start_row: int = 3,
) -> None:
    _style_banner(ws, banner, len(headers))
    _write_header_row(ws, start_row - 1, headers)
    r = start_row
    if not rows:
        for j in range(len(headers)):
            ws.cell(r, j + 1).value = "—"
            ws.cell(r, j + 1).alignment = _WRAP_TOP
        r += 1
    else:
        for row in rows:
            for j, val in enumerate(row):
                cell = ws.cell(r, j + 1)
                cell.value = val
                cell.alignment = _WRAP_TOP
            r += 1
    _autosize_cols(ws, len(headers))


def _write_milestones_hierarchical(ws: Any, ms: list[Any], *, start_row: int = 3) -> None:
    headers = ["ID", "Milestone", "Weeks", "Hours", "Admin focus", "Frontend focus", "Deliverable line"]
    _style_banner(ws, "Milestones — phase block merged (cols 1–6); one row per deliverable in col 7", len(headers))
    _write_header_row(ws, start_row - 1, headers)
    r = start_row
    for x in ms or []:
        if not isinstance(x, dict):
            continue
        mid = str(x.get("id", ""))[:20]
        title = str(x.get("title", ""))[:500]
        wk = int(x.get("weeks_estimate", 0) or 0)
        hr = int(x.get("hours_estimate", 0) or 0)
        ad = str(x.get("admin_scope_summary", ""))[:3500]
        fd = str(x.get("frontend_scope_summary", ""))[:3500]
        kd = str(x.get("key_deliverables", ""))[:4500]
        ec = str(x.get("exit_criteria", ""))[:3000]
        parent = f"{title}\nHours: {hr} · Weeks est.: {wk}\nExit: {ec}"
        bullets: list[str] = []
        for part in (kd, ad, fd):
            _, bs = _extract_parent_and_bullets(part.replace(";", "\n"))
            bullets.extend(bs)
        if not bullets:
            bullets = [kd[:2000] if kd.strip() else "(Define deliverables with client)"]
        bullets = bullets[:35]

        rp = r
        ws.cell(r, 1).value = mid
        ws.cell(r, 2).value = parent
        ws.cell(r, 3).value = wk
        ws.cell(r, 4).value = hr
        ws.cell(r, 5).value = ad[:3000] if ad else "—"
        ws.cell(r, 6).value = fd[:3000] if fd else "—"

        if len(bullets) == 1:
            ws.cell(r, 7).value = bullets[0]
            for c in range(1, 8):
                ws.cell(r, c).alignment = _WRAP_TOP
            r += 1
            continue

        ws.cell(r, 7).value = "(deliverable lines ↓)"
        for c in range(1, 8):
            ws.cell(r, c).alignment = _WRAP_TOP
        r += 1
        for b in bullets:
            ws.cell(r, 1).value = ""
            ws.cell(r, 2).value = ""
            ws.cell(r, 3).value = ""
            ws.cell(r, 4).value = ""
            ws.cell(r, 5).value = ""
            ws.cell(r, 6).value = ""
            ws.cell(r, 7).value = b
            for c in range(1, 8):
                ws.cell(r, c).alignment = _WRAP_TOP
            r += 1
        end = r - 1
        if end > rp:
            for col in (1, 2, 3, 4, 5, 6):
                ws.merge_cells(start_row=rp, start_column=col, end_row=end, end_column=col)
            for rr in range(rp, end + 1):
                for cc in (1, 2, 3, 4, 5, 6):
                    ws.cell(rr, cc).alignment = _WRAP_CENTER
                ws.cell(rr, 7).alignment = _WRAP_TOP

    if r == start_row:
        ws.cell(r, 1).value = "M1"
        ws.cell(r, 2).value = "No milestones — regenerate after scope extraction."
        for c in range(3, 8):
            ws.cell(r, c).value = "—"
        for c in range(1, 8):
            ws.cell(r, c).alignment = _WRAP_TOP
    _autosize_cols(ws, 7)


def _write_summary_sheet(ws: Any, pl: dict[str, Any], project: Project, markdown: str, document_title: str) -> None:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    proj_title = str(pl.get("project_title") or project.name)
    doc_title = (document_title or "").strip() or proj_title
    client = str(pl.get("client_context") or project.client_name or "—")
    th = pl.get("total_hours_estimate")
    try:
        hours = int(th) if th is not None else 0
    except (TypeError, ValueError):
        hours = 0
    n_ad = len(pl.get("admin_modules") or [])
    n_fe = len(pl.get("frontend_pages") or [])
    n_fig = len(pl.get("figma_ux_items") or [])
    n_u = len(pl.get("understanding_rows") or [])
    summ = str(pl.get("understanding_summary") or "").strip()

    rows: list[tuple[str, str]] = [
        ("Document title", doc_title[:500]),
        ("Project", proj_title[:500]),
        ("Client / context", client),
        ("Total hours (order-of-magnitude)", hours if hours else "—"),
        ("Admin modules (rows)", n_ad),
        ("Frontend pages (rows)", n_fe),
        ("Figma screens (rows)", n_fig),
        ("Understanding rows", n_u),
        ("Generated at", now),
        ("SOW Markdown (chars)", len(markdown or "")),
    ]
    _style_banner(ws, "SOW export — executive summary", 2)
    _write_header_row(ws, 2, ["Field", "Value"])
    r = 3
    for k, v in rows:
        ws.cell(r, 1).value = k
        ws.cell(r, 2).value = v
        ws.cell(r, 1).alignment = _WRAP_TOP
        ws.cell(r, 2).alignment = _WRAP_TOP
        r += 1
    if summ:
        r += 1
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=2)
        ws.cell(r, 1).value = "Understanding summary (narrative)"
        ws.cell(r, 1).font = Font(bold=True)
        r += 1
        ws.merge_cells(start_row=r, start_column=1, end_row=r + 2, end_column=2)
        ws.cell(r, 1).value = summ[:12000]
        ws.cell(r, 1).alignment = _WRAP_TOP
    _autosize_cols(ws, 2)


def _write_sow_markdown_sheet(ws: Any, markdown: str) -> None:
    md = markdown or ""
    _style_banner(ws, "Statement of Work — full Markdown (reference)", 1)
    ws.cell(3, 1).value = md[:1_000_000] if len(md) <= 1_000_000 else md[:1_000_000] + "\n\n…(truncated)"
    ws.cell(3, 1).alignment = _WRAP_TOP
    ws.column_dimensions["A"].width = 110


def default_export_rel_path(project_id: UUID, document_id: UUID) -> str:
    return f"{project_id}/sow_{document_id}.xlsx"


def sow_markdown_to_xlsx_bytes(
    markdown: str,
    *,
    title: str,
    project: Project,
    excel_payload: dict[str, Any] | None = None,
) -> bytes:
    pl = excel_payload if isinstance(excel_payload, dict) else {}
    wb = Workbook()
    default_sheet = wb.active
    wb.remove(default_sheet)

    ws0 = wb.create_sheet(_sanitize_sheet_title("Summary"), 0)
    _write_summary_sheet(ws0, pl, project, markdown, title)

    ws_u = wb.create_sheet(_sanitize_sheet_title("Understanding"), 1)
    _write_understanding_hierarchical(ws_u, pl, start_row=3)

    req_rows: list[list[str | int | None]] = []
    for it in pl.get("requirements_traceability") or []:
        if isinstance(it, dict):
            req_rows.append([str(it.get("source") or "")[:300], str(it.get("summary") or "")[:6000]])
    ws_r = wb.create_sheet(_sanitize_sheet_title("Requirements"), 2)
    _write_table_simple(
        ws_r,
        banner="Requirements traceability — from uploads / notes corpus",
        headers=["Source / document", "Summary"],
        rows=req_rows,
        start_row=3,
    )

    ws_a = wb.create_sheet(_sanitize_sheet_title("Admin backend"), 3)
    _write_admin_hierarchical(ws_a, list(pl.get("admin_modules") or []), start_row=3)

    ws_f = wb.create_sheet(_sanitize_sheet_title("Frontend"), 4)
    _write_frontend_hierarchical(ws_f, list(pl.get("frontend_pages") or []), start_row=3)

    ws_fg = wb.create_sheet(_sanitize_sheet_title("Figma UX"), 5)
    _write_figma_hierarchical(ws_fg, list(pl.get("figma_ux_items") or []), start_row=3)

    ws_m = wb.create_sheet(_sanitize_sheet_title("Milestones"), 6)
    _write_milestones_hierarchical(ws_m, list(pl.get("milestones") or []), start_row=3)

    bl_rows = [[str(x.get("item", ""))[:4500]] for x in (pl.get("blockers") or []) if isinstance(x, dict)]
    ws_b = wb.create_sheet(_sanitize_sheet_title("Risks blockers"), 7)
    _write_table_simple(ws_b, banner="Risks & blockers", headers=["Item"], rows=bl_rows, start_row=3)

    dep_rows = [[str(x.get("item", ""))[:4500]] for x in (pl.get("dependencies") or []) if isinstance(x, dict)]
    ws_d = wb.create_sheet(_sanitize_sheet_title("Dependencies"), 8)
    _write_table_simple(ws_d, banner="Dependencies & assumptions", headers=["Item"], rows=dep_rows, start_row=3)

    q_rows: list[list[str]] = []
    for x in pl.get("questions_for_client") or []:
        if isinstance(x, dict):
            q_rows.append([str(x.get("question", ""))[:4500], str(x.get("context", ""))[:2000]])
    ws_q = wb.create_sheet(_sanitize_sheet_title("Client questions"), 9)
    _write_table_simple(
        ws_q,
        banner="Open questions for the client",
        headers=["Question", "Context"],
        rows=q_rows,
        start_row=3,
    )

    ws_md = wb.create_sheet(_sanitize_sheet_title("SOW Markdown"), 10)
    _write_sow_markdown_sheet(ws_md, markdown)

    bio = BytesIO()
    wb.save(bio)
    return bio.getvalue()
