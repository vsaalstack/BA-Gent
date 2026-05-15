"""Static knowledge describing canonical SOW / Milestone Excel layouts (EU Solar templates).

These chunks are merged into `all_segments()` so RAG + SOW prompts stay aligned with the
stored `.xlsx` templates under `backend/data/excel_templates/`.
"""

from __future__ import annotations

# Merged into `segments.all_segments()` (keeps one flat corpus for lexical / Chroma indexing).
EXCEL_FORMAT_SEGMENTS: list[dict[str, str]] = [
    {
        "id": "excel_eu_scope_workbook",
        "domain": "sow",
        "topic": "excel_scope_export",
        "text": (
            "SOW **Excel exports are fully dynamic** (no vendor example workbook embedded). The generator "
            "builds a fresh workbook with sheets such as: **Overview** (project/client metadata), "
            "**Requirements** (captured notes), **Understanding** (summary from the SOW), **Figma UX**, "
            "**Admin**, **Frontend**, **Blockers**, **Dependencies**, **Client questions**, and **SOW sections** "
            "(each `##` heading as a row with highlights + full text). Tabular sheets use Sr. No. columns, "
            "clear headers, and wrapped text. Row models are filled from a Groq JSON extraction pass merged "
            "with heuristics from the Markdown SOW so content always reflects the client engagement. "
            "Reference files under `data/excel_templates/` describe milestone table conventions only; "
            "they are not copied into SOW exports."
        ),
    },
    {
        "id": "excel_eu_milestone_workbook",
        "domain": "sow",
        "topic": "excel_milestone_template",
        "text": (
            "Canonical **milestone** Excel (reference: `eu_solar_milestone_template.xlsx`) has sheets "
            "**Milestone 1**, **Milestone 2**, **Milestone 3**. On each sheet: **row 3** column B holds "
            "a scope banner (pattern like `Scope document | <stream>`). **Row 4** headers in **B:G** are: "
            "`Sr.No`, `Page/Module`, `Feature`, `Sub Feature`, `Description`, `FE/BE`. Data starts "
            "**row 5**: Sr.No (numeric/string), Page/Module, Feature, Sub Feature, long Description, "
            "and FE/BE tags such as `FE`, `BE`, or `FE + BE`. When planning phased delivery tables for "
            "export to this format, one row per deliverable with clear FE/BE ownership and testable "
            "descriptions. Future generators should clone this header block and fill from row 5 downward "
            "without altering the header row semantics."
        ),
    },
]
