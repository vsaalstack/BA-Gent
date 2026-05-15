"""Extract rich JSON for dynamic SOW Excel — senior BA style (requirements, UX, milestones)."""

from __future__ import annotations

import json
import re
from typing import Any

from app.core.config import get_settings
from app.llm.groq import GroqError, chat_completion
from app.models import Project

# (display name for Figma page, keyword substrings in requirements / SOW)
_SCREEN_CATALOG: list[tuple[str, tuple[str, ...]]] = [
    ("Homepage / landing", ("homepage", "home page", "landing", "marketing site", "start page")),
    ("User login", ("login", "sign in", "signin", "authenticate", "session")),
    ("Registration / sign up", ("register", "sign up", "signup", "create account", "onboarding")),
    ("Forgot password", ("forgot password", "lost password", "password recovery request")),
    ("Reset password", ("reset password", "password reset", "set new password")),
    ("User profile / account", ("profile", "my account", "account settings", "user dashboard")),
    ("Product listing / catalogue", ("product list", "catalogue", "catalog", "browse products", "shop")),
    ("Product detail", ("product detail", "pdp", "product page", "sku detail")),
    ("Shopping cart", ("cart", "basket", "shopping bag")),
    ("Checkout", ("checkout", "place order", "payment step")),
    ("Order confirmation", ("order confirmation", "thank you", "order success")),
    ("Blog index", ("blog list", "articles list", "news listing")),
    ("Blog article (single)", ("blog post", "article detail", "single blog")),
    ("Search results", ("search results", "global search")),
    ("Contact / support", ("contact us", "support form", "help desk")),
    ("CMS / static pages", ("terms", "privacy", "legal", "about us", "faq")),
    ("Admin login", ("admin login", "staff login", "backoffice login")),
    ("Admin dashboard", ("admin dashboard", "operations dashboard", "control panel")),
    ("User / role management (admin)", ("user management", "roles", "rbac", "permissions admin")),
    ("Reports & exports (admin)", ("reports", "export csv", "analytics admin")),
    ("Notifications centre", ("notifications", "inbox", "alerts")),
    ("Settings (app-wide)", ("settings page", "preferences", "configuration ui")),
    ("Error / empty states", ("404", "not found", "empty state", "error page")),
]

# Generic Figma rows only if inference finds almost nothing
_FIGMA_FALLBACK_MIN = 4


def _split_h2_sections(markdown: str) -> list[tuple[str, str]]:
    lines = markdown.replace("\r\n", "\n").split("\n")
    sections: list[tuple[str, str]] = []
    current_title = "Overview"
    buf: list[str] = []
    heading_re = re.compile(r"^##\s+(.+?)\s*$")
    for line in lines:
        m = heading_re.match(line)
        if m:
            if buf:
                sections.append((current_title, "\n".join(buf).strip()))
            current_title = m.group(1).strip()
            buf = []
        else:
            buf.append(line)
    if buf or not sections:
        sections.append((current_title, "\n".join(buf).strip()))
    return sections


def _parse_json_object(content: str) -> dict[str, Any]:
    text = (content or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text).strip()
    return json.loads(text)


def _split_into_paragraphs(text: str, max_rows: int = 40) -> list[str]:
    t = (text or "").strip()
    if not t:
        return []
    chunks = re.split(r"\n\s*\n+", t)
    rows: list[str] = []
    for ch in chunks:
        s = ch.strip().replace("\n", " ")
        if len(s) > 1200:
            for i in range(0, len(s), 1100):
                rows.append(s[i : i + 1100].strip())
        elif s:
            rows.append(s)
        if len(rows) >= max_rows:
            break
    return rows


def heuristic_total_hours(
    corpus: str,
    markdown: str,
    n_admin: int,
    n_fe: int,
    n_figma: int,
) -> int:
    """Rough order-of-magnitude — scales with material volume and surface area (never a fixed 1000)."""
    w = max(len(corpus), 500) + max(len(markdown), 500)
    base = 72 + min(w // 2200, 140) * 36
    surface = n_admin * 36 + n_fe * 28 + n_figma * 12
    h = base + surface
    return int(min(max(h, 80), 14_000))


def resolve_total_hours(
    extracted_hours: Any,
    corpus: str,
    markdown: str,
    admin: list[Any] | None,
    fe: list[Any] | None,
    figma: list[Any] | None,
) -> int:
    """Reject lazy ~1000 defaults; prefer heuristic when model output is generic or missing."""
    heur = heuristic_total_hours(
        corpus,
        markdown,
        len(admin or []),
        len(fe or []),
        len(figma or []),
    )
    try:
        eh = int(extracted_hours)
    except (TypeError, ValueError):
        eh = 0
    if eh <= 0:
        return heur
    # Models often echo "1000" as a placeholder — replace with data-driven heuristic
    if 850 <= eh <= 1150:
        return heur
    return int(min(max(eh, 96), 14_000))


def infer_figma_pages_from_requirements(corpus: str, markdown: str) -> list[dict[str, str]]:
    """One Figma row per likely screen/page inferred from requirements + SOW text."""
    bag = f"{corpus}\n{markdown}".lower()
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for label, kws in _SCREEN_CATALOG:
        if any(k in bag for k in kws):
            key = label.lower()
            if key not in seen:
                seen.add(key)
                out.append(
                    {
                        "name": label,
                        "description": (
                            f"Figma frame set: layout, components, responsive variants, and interaction notes "
                            f"for `{label}` — derived from stated requirements."
                        ),
                        "priority": "Requirements-driven",
                    }
                )
    return out[:28]


def _sow_figma_section_rows(markdown: str) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for title, body in _split_h2_sections(markdown):
        tl = title.lower()
        if any(k in tl for k in ("figma", "wireframe", "ux", "prototype", "mock")):
            rows.append(
                {
                    "name": title[:200],
                    "description": (body or "")[:5000],
                    "priority": "From SOW",
                }
            )
    return rows


def _merge_figma_lists(a: list[dict[str, str]], b: list[dict[str, str]]) -> list[dict[str, str]]:
    by: dict[str, dict[str, str]] = {}
    for src in (a, b):
        for x in src:
            k = (x.get("name") or "").strip().lower()
            if k and k not in by:
                by[k] = x
    merged = list(by.values())
    if len(merged) < _FIGMA_FALLBACK_MIN:
        for n, d, p in (
            ("Design system & tokens", "Colour, typography, spacing, core components for dev hand-off.", "Cross-cutting"),
            ("Responsive layout grid", "Breakpoints and grid rules shared across templates.", "Cross-cutting"),
        ):
            k = n.lower()
            if k not in by and len(merged) < _FIGMA_FALLBACK_MIN + 2:
                merged.append({"name": n, "description": d, "priority": p})
    return merged[:28]


def _fallback_requirements_rows(corpus: str) -> list[dict[str, str]]:
    if not corpus or corpus.startswith("("):
        return [{"source": "workspace", "summary": corpus}]
    blocks = re.split(r"\n---\n", corpus)
    out: list[dict[str, str]] = []
    for b in blocks:
        b = b.strip()
        if not b:
            continue
        first = b.split("\n", 1)[0].strip()
        src = first[:200] if first.startswith("##") else "requirements"
        body = b[len(first) :].strip() if first.startswith("##") else b
        for para in _split_into_paragraphs(body, max_rows=8):
            out.append({"source": src[:200], "summary": para[:4000]})
        if len(out) >= 35:
            break
    return out or [{"source": "workspace", "summary": corpus[:8000]}]


def _understanding_rows_from_corpus_then_md(corpus: str, markdown: str) -> list[dict[str, str]]:
    """Primary: uploaded + notes corpus; supplement with SOW executive sections."""
    rows: list[dict[str, str]] = []
    if (corpus or "").strip() and not corpus.strip().startswith("("):
        blocks = re.split(r"\n---\n", corpus.strip())
        for bi, b in enumerate(blocks):
            b = b.strip()
            if not b:
                continue
            lines = b.split("\n", 1)
            head = lines[0].strip()[:180]
            body = lines[1].strip() if len(lines) > 1 else ""
            lens = head if head.startswith("##") else f"Requirements pack (block {bi + 1})"
            for para in _split_into_paragraphs(body or b, max_rows=10):
                rows.append({"lens": lens[:200], "insight": para[:4500]})
            if len(rows) >= 45:
                break
    for title, body in _split_h2_sections(markdown):
        t = title.lower()
        if any(k in t for k in ("executive", "objective", "scope", "business", "summary")):
            for para in _split_into_paragraphs(body, max_rows=5):
                rows.append({"lens": f"SOW — {title}"[:200], "insight": para[:4500]})
        if len(rows) >= 55:
            break
    if not rows:
        for title, body in _split_h2_sections(markdown)[:8]:
            for para in _split_into_paragraphs(body, max_rows=3):
                rows.append({"lens": title[:180], "insight": para[:4500]})
    return rows[:55]


def _split_scope_body_admin_fe(body: str) -> tuple[str, str]:
    a_lines: list[str] = []
    f_lines: list[str] = []
    keys_admin = (
        "api",
        "database",
        "integration",
        "rbac",
        "role",
        "security",
        "server",
        "batch",
        "export",
        "audit",
        "tenant",
        "webhook",
        "encryption",
        "compliance",
        "ledger",
        "queue",
        "cron",
    )
    keys_fe = (
        "ui",
        "page",
        "screen",
        "form",
        "dashboard",
        "search",
        "filter",
        "wizard",
        "notification",
        "email",
        "cart",
        "checkout",
        "responsive",
        "mobile",
        "portal",
        "journey",
    )
    for line in (body or "").splitlines():
        low = line.lower()
        if any(k in low for k in keys_admin):
            a_lines.append(line)
        elif any(k in low for k in keys_fe):
            f_lines.append(line)
        else:
            f_lines.append(line)
    ab = "\n".join(a_lines).strip() or (body or "")[:3500]
    fb = "\n".join(f_lines).strip() or (body or "")[:3500]
    return ab[:7000], fb[:7000]


def _fallback_admin_frontend(markdown: str) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    admin: list[dict[str, str]] = []
    fe: list[dict[str, str]] = []
    for title, body in _split_h2_sections(markdown):
        t = title.lower()
        b = (body or "").strip()
        row_ad = {
            "module": title[:200],
            "backend_scope": "",
            "sections_settings_jobs": b[:6000],
            "integrations": "",
            "notes": "Mapped from SOW — refine in technical design.",
        }
        row_fe = {
            "page": title[:200],
            "sections_components": b[:6000],
            "states_behaviours": "",
            "admin_api_touchpoints": "",
            "notes": "Mapped from SOW — decompose into UI components during UX.",
        }
        if "admin" in t or "console" in t or "rbac" in t or "role" in t:
            admin.append(row_ad)
        elif any(x in t for x in ("frontend", "ui", "page", "portal", "customer", "installer", "mobile")):
            fe.append(row_fe)
        elif "scope" in t or "deliverable" in t or "technical" in t:
            ab, fb = _split_scope_body_admin_fe(b)
            admin.append(
                {
                    "module": f"Scope — {title}"[:200],
                    "backend_scope": "Services, data, and rules implied below.",
                    "sections_settings_jobs": ab[:7000],
                    "integrations": "",
                    "notes": "Backend-leaning lines from shared scope.",
                }
            )
            fe.append(
                {
                    "page": f"Experience scope — {title}"[:200],
                    "sections_components": fb[:7000],
                    "states_behaviours": "Happy path + validation states TBD in UX.",
                    "admin_api_touchpoints": "Align with APIs from admin scope for this increment.",
                    "notes": "UX-leaning lines from shared scope.",
                }
            )
    return admin[:45], fe[:45]


def _fallback_blockers_deps(markdown: str) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    blockers: list[dict[str, str]] = []
    deps: list[dict[str, str]] = []
    for title, body in _split_h2_sections(markdown):
        t = title.lower()
        b = body or ""
        if "risk" in t or "mitigation" in t:
            for line in b.split("\n"):
                s = line.strip()
                if s and (s.startswith(("-", "*")) or re.match(r"^\d+\.", s)):
                    blockers.append({"item": re.sub(r"^[-*•\d.)\s]+", "", s)[:3500]})
        if "depend" in t or "assumption" in t:
            for line in b.split("\n"):
                s = line.strip()
                if s and (s.startswith(("-", "*")) or re.match(r"^\d+\.", s)):
                    deps.append({"item": re.sub(r"^[-*•\d.)\s]+", "", s)[:3500]})
    if not blockers:
        blockers = [
            {"item": "Scope creep if change-control and signed BRD are not enforced before build."},
            {"item": "Third-party API / sandbox instability delaying integration and UAT."},
        ]
    if not deps:
        deps = [
            {"item": "Client subject-matter experts available for workshops, decisions, and UAT slots."},
            {"item": "Access to credentials, DNS, analytics, payment test keys, and legacy data exports."},
        ]
    return blockers[:32], deps[:32]


def _contextual_milestones(
    admin: list[dict[str, str]],
    frontend: list[dict[str, str]],
    total_hours: int,
    project_name: str,
) -> list[dict[str, Any]]:
    """Three phased milestones with titles and deliverables tied to actual module/page names."""
    n = 3
    ams = [str(a.get("module", "")).strip() for a in admin if str(a.get("module", "")).strip()]
    pgs = [str(f.get("page", "")).strip() for f in frontend if str(f.get("page", "")).strip()]

    def _split_round_robin(lst: list[str], buckets: int) -> list[list[str]]:
        outb: list[list[str]] = [[] for _ in range(buckets)]
        for i, x in enumerate(lst):
            outb[i % buckets].append(x)
        return outb

    ab = _split_round_robin(ams, n) if ams else [[], [], []]
    fb = _split_round_robin(pgs, n) if pgs else [[], [], []]
    hours = [total_hours // n] * n
    hours[0] += total_hours % n
    phase_labels = (
        f"{project_name}: foundations & core surfaces",
        f"{project_name}: feature depth, workflows & integrations",
        f"{project_name}: hardening, UAT, launch readiness",
    )
    out: list[dict[str, Any]] = []
    for i in range(n):
        ai, fi = ab[i], fb[i]
        headline = ", ".join((ai[:2] + fi[:2])[:5]) or "agreed backlog slice"
        title = f"M{i + 1} — {phase_labels[i][:120]} — {headline[:160]}"
        kd_parts = [f"Admin: {x}" for x in ai[:10]] + [f"Frontend: {x}" for x in fi[:10]]
        kd = "; ".join(kd_parts)[:4000]
        ec = (
            f"Staging release includes: {headline}. "
            f"No Sev-1 defects; regression pack green; PO sign-off on acceptance checklist for M{i + 1}."
        )[:3000]
        out.append(
            {
                "id": f"M{i + 1}",
                "title": title[:400],
                "weeks_estimate": max(2, hours[i] // 80),
                "hours_estimate": hours[i],
                "admin_scope_summary": "; ".join(ai)[:4000],
                "frontend_scope_summary": "; ".join(fi)[:4000],
                "key_deliverables": kd or f"Increment {i + 1} agreed scope for {project_name}",
                "exit_criteria": ec,
                "admin_items": ai,
                "frontend_items": fi,
            }
        )
    return out


def fallback_excel_payload(markdown: str, project: Project, requirements_corpus: str) -> dict[str, Any]:
    sections = _split_h2_sections(markdown)
    fb_ad, fb_fe = _fallback_admin_frontend(markdown)
    bl, dep = _fallback_blockers_deps(markdown)
    questions: list[dict[str, str]] = []
    for title, body in sections:
        t = title.lower()
        b = body or ""
        if "clarif" in t or "question" in t or "assumption" in t:
            for line in b.split("\n"):
                s = line.strip()
                if "[CLARIFICATION" in s.upper() or ("?" in s and len(s) > 15):
                    questions.append({"question": s[:3500], "context": title[:200]})

    fig_inf = infer_figma_pages_from_requirements(requirements_corpus, markdown)
    fig_sow = _sow_figma_section_rows(markdown)
    fig_merged = _merge_figma_lists(fig_inf, fig_sow)

    th = heuristic_total_hours(
        requirements_corpus,
        markdown,
        len(fb_ad),
        len(fb_fe),
        len(fig_merged),
    )
    ms = _contextual_milestones(fb_ad, fb_fe, th, project.name)

    return {
        "project_title": project.name,
        "client_context": f"{project.client_name}" + (f" · {project.industry}" if project.industry else ""),
        "understanding_summary": "",
        "requirements_traceability": _fallback_requirements_rows(requirements_corpus),
        "understanding_rows": _understanding_rows_from_corpus_then_md(requirements_corpus, markdown),
        "figma_ux_items": fig_merged,
        "admin_modules": fb_ad,
        "frontend_pages": fb_fe,
        "blockers": bl,
        "dependencies": dep,
        "questions_for_client": questions[:28],
        "milestones": ms,
        "total_hours_estimate": th,
    }


def _norm_req_rows(items: Any) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    if not isinstance(items, list):
        return out
    for it in items:
        if isinstance(it, dict):
            s = str(it.get("source") or "").strip()[:300]
            u = str(it.get("summary") or it.get("excerpt") or "").strip()
            if u:
                out.append({"source": s or "source", "summary": u[:6000]})
    return out


def _norm_understanding_rows(items: Any) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    if not isinstance(items, list):
        return out
    for it in items:
        if isinstance(it, dict):
            lens = str(it.get("lens") or it.get("dimension") or "").strip()[:200]
            ins = str(it.get("insight") or it.get("analyst_insight") or "").strip()
            if ins:
                out.append({"lens": lens or "Analysis", "insight": ins[:5000]})
    return out


def _norm_figma(items: Any) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    if not isinstance(items, list):
        return out
    for it in items:
        if isinstance(it, dict):
            n = str(it.get("name") or "").strip()
            d = str(it.get("description") or "").strip()
            pr = str(it.get("priority") or "").strip()[:80]
            if n or d:
                out.append({"name": n[:400], "description": d[:8000], "priority": pr})
    return out


def _norm_admin(items: Any) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    if not isinstance(items, list):
        return out
    for it in items:
        if isinstance(it, dict):
            m = str(it.get("module") or "").strip()
            bs = str(it.get("backend_scope") or it.get("api_jobs") or "").strip()
            sec = str(it.get("sections_settings_jobs") or it.get("features") or "").strip()
            inte = str(it.get("integrations") or "").strip()
            n = str(it.get("notes") or "").strip()
            if m or sec or bs:
                out.append(
                    {
                        "module": m[:400],
                        "backend_scope": bs[:4000],
                        "sections_settings_jobs": sec[:8000],
                        "integrations": inte[:2000],
                        "notes": n[:2000],
                    }
                )
    return out


def _norm_frontend(items: Any) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    if not isinstance(items, list):
        return out
    for it in items:
        if isinstance(it, dict):
            p = str(it.get("page") or "").strip()
            sec = str(it.get("sections_components") or it.get("features") or "").strip()
            st = str(it.get("states_behaviours") or "").strip()
            ad = str(it.get("admin_api_touchpoints") or "").strip()
            n = str(it.get("notes") or "").strip()
            if p or sec:
                out.append(
                    {
                        "page": p[:400],
                        "sections_components": sec[:8000],
                        "states_behaviours": st[:3000],
                        "admin_api_touchpoints": ad[:2000],
                        "notes": n[:2000],
                    }
                )
    return out


def _norm_items(items: Any) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    if not isinstance(items, list):
        return out
    for it in items:
        if isinstance(it, dict):
            x = str(it.get("item") or "").strip()
            if x:
                out.append({"item": x[:4500]})
        elif isinstance(it, str) and it.strip():
            out.append({"item": it.strip()[:4500]})
    return out


def _norm_questions(items: Any) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    if not isinstance(items, list):
        return out
    for it in items:
        if isinstance(it, dict):
            q = str(it.get("question") or "").strip()
            c = str(it.get("context") or "").strip()
            if q:
                out.append({"question": q[:4500], "context": c[:2000]})
    return out


def _norm_milestones(items: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if not isinstance(items, list):
        return out
    for it in items:
        if not isinstance(it, dict):
            continue
        mid = str(it.get("id") or it.get("milestone") or "").strip()[:20]
        title = str(it.get("title") or "").strip()[:400]
        wk = it.get("weeks_estimate")
        hr = it.get("hours_estimate")
        try:
            wki = int(wk) if wk is not None else 0
        except (TypeError, ValueError):
            wki = 0
        try:
            hri = int(hr) if hr is not None else 0
        except (TypeError, ValueError):
            hri = 0
        ai = it.get("admin_items")
        fi = it.get("frontend_items")
        out.append(
            {
                "id": mid or f"M{len(out) + 1}",
                "title": title or f"Milestone {len(out) + 1}",
                "weeks_estimate": wki,
                "hours_estimate": hri,
                "admin_scope_summary": str(it.get("admin_scope_summary") or "")[:4000],
                "frontend_scope_summary": str(it.get("frontend_scope_summary") or "")[:4000],
                "key_deliverables": str(it.get("key_deliverables") or "")[:4000],
                "exit_criteria": str(it.get("exit_criteria") or "")[:3000],
                "admin_items": ai if isinstance(ai, list) else [],
                "frontend_items": fi if isinstance(fi, list) else [],
            }
        )
        if len(out) >= 6:
            break
    return out


def normalize_excel_payload(raw: dict[str, Any] | None) -> dict[str, Any]:
    if not raw:
        return {}
    th = raw.get("total_hours_estimate")
    try:
        total_h = int(th) if th is not None else 0
    except (TypeError, ValueError):
        total_h = 0
    return {
        "project_title": str(raw.get("project_title") or "").strip()[:500],
        "client_context": str(raw.get("client_context") or "").strip()[:2000],
        "understanding_summary": str(raw.get("understanding_summary") or "").strip()[:32000],
        "requirements_traceability": _norm_req_rows(raw.get("requirements_traceability")),
        "understanding_rows": _norm_understanding_rows(raw.get("understanding_rows")),
        "figma_ux_items": _norm_figma(raw.get("figma_ux_items")),
        "admin_modules": _norm_admin(raw.get("admin_modules")),
        "frontend_pages": _norm_frontend(raw.get("frontend_pages")),
        "blockers": _norm_items(raw.get("blockers")),
        "dependencies": _norm_items(raw.get("dependencies")),
        "questions_for_client": _norm_questions(raw.get("questions_for_client")),
        "milestones": _norm_milestones(raw.get("milestones")),
        "total_hours_estimate": total_h,
    }


EXTRACTION_SCHEMA = r"""{
  "project_title": string,
  "client_context": string,
  "total_hours_estimate": number,
  "requirements_traceability": [{"source": string, "summary": string}],
  "understanding_rows": [{"lens": string, "insight": string}],
  "figma_ux_items": [{"name": string, "description": string, "priority": string}],
  "admin_modules": [{
    "module": string,
    "backend_scope": string,
    "sections_settings_jobs": string,
    "integrations": string,
    "notes": string
  }],
  "frontend_pages": [{
    "page": string,
    "sections_components": string,
    "states_behaviours": string,
    "admin_api_touchpoints": string,
    "notes": string
  }],
  "blockers": [{"item": string}],
  "dependencies": [{"item": string}],
  "questions_for_client": [{"question": string, "context": string}],
  "milestones": [{
    "id": string,
    "title": string,
    "weeks_estimate": number,
    "hours_estimate": number,
    "admin_scope_summary": string,
    "frontend_scope_summary": string,
    "key_deliverables": string,
    "exit_criteria": string,
    "admin_items": [string],
    "frontend_items": [string]
  }]
}"""


async def extract_excel_structure(
    markdown: str,
    project: Project,
    requirements_corpus: str,
) -> dict[str, Any]:
    settings = get_settings()
    # Slightly smaller windows than full SOW call — cuts TPM on the second back-to-back request.
    corpus = (requirements_corpus or "")[:100_000]
    md = markdown[:85_000] if len(markdown) > 85_000 else markdown
    excel_model = (settings.groq_excel_model or "").strip() or None

    system = (
        "You are a principal IT business analyst (15+ years). Output ONLY valid JSON — no markdown fences, "
        "no commentary. All content must be grounded in the **requirements pack** and SOW for THIS client only.\n"
        "Rules:\n"
        "1) total_hours_estimate: derive a **realistic** order-of-magnitude for design+build from scope size, "
        "integrations, and surfaces — it MUST vary by engagement. **Never** output 1000 unless the evidence "
        "genuinely supports ~1000 hours; typical ranges: small MVP 120–400, mid 400–1200, large 1200–6000+.\n"
        "2) understanding_rows: **prioritize** the requirements pack (uploads/notes); each row one lens + "
        "detailed insight; cite implicit decisions and gaps.\n"
        "3) figma_ux_items: **one row per distinct screen or page** that needs Figma (e.g. Homepage, Login, "
        "Registration, Profile, Product listing, Product detail, Blog list, Single blog, Cart, Checkout, "
        "Password flows, Admin dashboard, etc.) — only include screens implied by the text.\n"
        "4) admin_modules / frontend_pages: concrete backend vs UI decomposition; no vague placeholders.\n"
        "5) milestones: exactly **3** phases unless the SOW explicitly defines another count. Each milestone "
        "must name **real** admin modules and frontend pages from your arrays; key_deliverables and exit_criteria "
        "must reference those names. Split total_hours_estimate across the three hours_estimate fields so they sum "
        "to total_hours_estimate.\n"
        "6) blockers & dependencies: specific to this engagement and delivery model."
    )

    user = f"""Fill this JSON shape exactly:
{EXTRACTION_SCHEMA}

## Requirements pack (primary evidence — uploads + notes)
{corpus or "(empty)"}

## Project
- Name: {project.name}
- Client: {project.client_name}
- Industry: {project.industry or "not specified"}
- Type: {project.project_type}

## Statement of Work (Markdown)
{md}
"""
    try:
        data = await chat_completion(
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            model=excel_model,
            temperature=0.18,
            max_tokens=min(4096, settings.groq_sow_max_tokens),
        )
        choices = data.get("choices") or []
        msg = (choices[0].get("message") or {}) if choices else {}
        content = (msg.get("content") or "").strip()
        if not content:
            return {}
        parsed = _parse_json_object(content)
        return normalize_excel_payload(parsed)
    except (GroqError, json.JSONDecodeError, KeyError, TypeError, ValueError):
        return {}


def merge_excel_payload(
    extracted: dict[str, Any],
    fallback: dict[str, Any],
    *,
    corpus: str = "",
    markdown: str = "",
    project: Project | None = None,
) -> dict[str, Any]:
    out = dict(fallback)
    ex = normalize_excel_payload(extracted)
    for key, val in ex.items():
        if val is None:
            continue
        if isinstance(val, str) and val.strip():
            out[key] = val
        elif isinstance(val, list) and len(val) > 0:
            out[key] = val
        elif isinstance(val, int) and val > 0 and key == "total_hours_estimate":
            out[key] = val

    pname = (project.name if project else "") or "Project"
    out["total_hours_estimate"] = resolve_total_hours(
        ex.get("total_hours_estimate"),
        corpus,
        markdown,
        list(out.get("admin_modules") or []),
        list(out.get("frontend_pages") or []),
        list(out.get("figma_ux_items") or []),
    )

    if not out.get("milestones"):
        out["milestones"] = _contextual_milestones(
            list(out.get("admin_modules") or []),
            list(out.get("frontend_pages") or []),
            int(out["total_hours_estimate"]),
            pname,
        )
    else:
        # Re-balance hours on milestones if model left zeros but total is set
        ms = list(out["milestones"])
        th = int(out["total_hours_estimate"])
        def _missing_hours(m: Any) -> bool:
            if not isinstance(m, dict):
                return True
            h = m.get("hours_estimate")
            try:
                hi = int(h)
            except (TypeError, ValueError):
                return True
            return hi <= 0

        if ms and th > 0 and all(_missing_hours(m) for m in ms):
            h_each = th // len(ms)
            rem = th % len(ms)
            for i, m in enumerate(ms):
                if isinstance(m, dict):
                    m["hours_estimate"] = h_each + (rem if i == 0 else 0)
            out["milestones"] = ms

    return out
