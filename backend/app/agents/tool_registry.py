"""Canonical agent + tool definitions for the BA OS SOW pipeline (UI + SSE alignment)."""

from __future__ import annotations

from typing import Any, TypedDict


class ToolDef(TypedDict):
    id: str
    label: str
    description: str


class AgentDef(TypedDict):
    id: str
    name: str
    summary: str


class PhaseDef(TypedDict):
    id: str
    step_key: str | None  # None = pre-run intake (shown in UI before Groq stream)
    title: str
    subtitle: str
    agent_id: str
    tool_ids: list[str]


AGENTS: list[AgentDef] = [
    {
        "id": "context_analyst",
        "name": "Context Analyst",
        "summary": "Loads project metadata, client notes, and optional extra context for downstream agents.",
    },
    {
        "id": "retrieval_specialist",
        "name": "Retrieval Specialist",
        "summary": "Builds a retrieval query and pulls knowledge snippets (lexical ranker or Chroma when enabled).",
    },
    {
        "id": "requirements_synthesizer",
        "name": "Requirements Synthesizer",
        "summary": "Assembles structured requirement context for the SOW author (no extra LLM in current build).",
    },
    {
        "id": "sow_author",
        "name": "SOW Author (Groq)",
        "summary": "Principal BA persona — drafts the Markdown Statement of Work from RAG + notes.",
    },
    {
        "id": "export_engineer",
        "name": "Export Engineer",
        "summary": "Extracts structured Excel rows (Groq JSON), renders a dynamic openpyxl workbook from the SOW, writes exports, validates, persists DB rows.",
    },
]

TOOLS: list[ToolDef] = [
    {
        "id": "intake.load_project",
        "label": "Load project record",
        "description": "Reads project name, client, industry, type from the database.",
    },
    {
        "id": "intake.load_notes",
        "label": "Load requirements / notes",
        "description": "Loads the working notes field used as the primary requirement text.",
    },
    {
        "id": "retrieval.build_query",
        "label": "Build retrieval query",
        "description": "Concatenates industry, project type, name, client, notes, and optional extra context.",
    },
    {
        "id": "retrieval.rank_chunks",
        "label": "Retrieve knowledge chunks",
        "description": "Lexical rank over curated segments, or Chroma similarity when CHROMA_ENABLED=true.",
    },
    {
        "id": "retrieval.compose_context",
        "label": "Compose RAG context block",
        "description": "Joins snippets into a single Markdown block for the LLM system prompt.",
    },
    {
        "id": "analysis.assemble_context",
        "label": "Assemble analysis context",
        "description": "Packages notes length, client identity, and trace metadata for the SOW step.",
    },
    {
        "id": "llm.build_messages",
        "label": "Build chat messages",
        "description": "Constructs system + user messages (BA persona + engagement summary + RAG).",
    },
    {
        "id": "llm.groq_completion",
        "label": "Groq chat completion",
        "description": "OpenAI-compatible chat call to Groq (configurable model, long max_tokens).",
    },
    {
        "id": "excel.extract_structure",
        "label": "Extract Excel structure (Groq JSON)",
        "description": "Groq JSON over requirements pack + SOW: traceability rows, understanding, Figma, admin/backend, frontend, risks, milestones.",
    },
    {
        "id": "excel.render_workbook",
        "label": "Render dynamic SOW workbook",
        "description": "openpyxl builds a new multi-sheet workbook from project + payload + Markdown (no template clone).",
    },
    {
        "id": "excel.write_export_file",
        "label": "Write export file",
        "description": "Persists .xlsx bytes under data/exports/<project_id>/.",
    },
    {
        "id": "validation.structure_checks",
        "label": "Validate Markdown + exports",
        "description": "Non-empty Markdown, workbook written, basic structural checks.",
    },
    {
        "id": "export.persist_documents",
        "label": "Persist document rows",
        "description": "SQLAlchemy flush of GeneratedDocument rows for Markdown and Excel artifacts.",
    },
]

# Ordered phases for UI progress (matches SOW run + logical intake).
PIPELINE_PHASES: list[PhaseDef] = [
    {
        "id": "intake",
        "step_key": None,
        "title": "Requirements intake",
        "subtitle": "Read project + client notes (before generation starts).",
        "agent_id": "context_analyst",
        "tool_ids": ["intake.load_project", "intake.load_notes"],
    },
    {
        "id": "similarity_search",
        "step_key": "similarity_search",
        "title": "Knowledge retrieval",
        "subtitle": "Internal patterns & Excel layout guidance from the knowledge base.",
        "agent_id": "retrieval_specialist",
        "tool_ids": [
            "retrieval.build_query",
            "retrieval.rank_chunks",
            "retrieval.compose_context",
        ],
    },
    {
        "id": "requirement_analysis",
        "step_key": "requirement_analysis",
        "title": "Requirement analysis",
        "subtitle": "Structured pass assembling context for the author agent.",
        "agent_id": "requirements_synthesizer",
        "tool_ids": ["analysis.assemble_context"],
    },
    {
        "id": "sow_generation",
        "step_key": "sow_generation",
        "title": "SOW drafting",
        "subtitle": "Groq LLM produces enterprise Markdown SOW.",
        "agent_id": "sow_author",
        "tool_ids": ["llm.build_messages", "llm.groq_completion"],
    },
    {
        "id": "excel_generation",
        "step_key": "excel_generation",
        "title": "Excel generation",
        "subtitle": "EU-style workbook from Markdown.",
        "agent_id": "export_engineer",
        "tool_ids": ["excel.extract_structure", "excel.render_workbook", "excel.write_export_file"],
    },
    {
        "id": "validation",
        "step_key": "validation",
        "title": "Validation",
        "subtitle": "Artifact sanity checks.",
        "agent_id": "export_engineer",
        "tool_ids": ["validation.structure_checks"],
    },
    {
        "id": "export_generation",
        "step_key": "export_generation",
        "title": "Export & persist",
        "subtitle": "Database rows for Markdown + Excel artifacts.",
        "agent_id": "export_engineer",
        "tool_ids": ["export.persist_documents"],
    },
]


def public_tool_registry() -> dict[str, Any]:
    """JSON-serializable registry for GET /api/agents/tool-registry and optional run_started payloads."""
    return {
        "version": 1,
        "agents": AGENTS,
        "tools": TOOLS,
        "phases": PIPELINE_PHASES,
    }
