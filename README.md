# BA Agent OS — Statement of Work (SOW) Generator

AI-assisted **Business Analyst workspace** that turns project requirements (notes + uploaded documents) into a **Markdown Statement of Work** and a structured **Excel workbook** suitable for client delivery. The system uses a multi-agent pipeline backed by **Groq** (LLM), **MySQL** (persistence), and a **Next.js** UI with live pipeline streaming.

---

## What it does

| Capability | Description |
|------------|-------------|
| **Projects** | Create engagements with client name, industry, project type, and working notes. |
| **Uploads** | Attach requirement files (stored under `backend/data/uploads/`). |
| **Knowledge retrieval** | Pulls curated BA/SOW patterns from an internal knowledge base (lexical ranker by default; optional Chroma vectors). |
| **SOW drafting** | Groq generates a long-form Markdown SOW grounded in notes, uploads, and RAG context. |
| **Excel export** | A second Groq pass extracts structured rows (understanding, Figma screens, admin/backend, frontend, milestones, risks) and **openpyxl** builds a multi-sheet `.xlsx` with merged parent/child rows (no bullet dumps in single cells). |
| **Live pipeline** | Server-Sent Events (SSE) show steps, tools, and logs while generation runs. |

---

## Agent pipeline (how the “agents” work)

The UI shows **five logical agents**. Under the hood they map to tools and pipeline steps:

| Agent | Role |
|-------|------|
| **Context Analyst** | Loads project metadata and requirement notes. |
| **Retrieval Specialist** | Builds a query and retrieves knowledge snippets (RAG). |
| **Requirements Synthesizer** | Packages context for the author (no extra LLM call today). |
| **SOW Author (Groq)** | Drafts the Markdown SOW (`llama-3.3-70b-versatile` by default). |
| **Export Engineer** | Extracts Excel JSON via Groq, renders workbook, validates, saves files. |

**Main automated steps** (see `backend/app/workflows/pipeline_definitions.py`):

1. Knowledge retrieval (`similarity_search`)
2. Requirement analysis (`requirement_analysis`)
3. SOW generation (`sow_generation`) — Groq
4. Excel generation (`excel_generation`) — Groq JSON + openpyxl
5. Validation & export persistence

Tool definitions for the UI are exposed at: `GET /api/agents/tool-registry`

---

## Prerequisites

- **Windows** (tested with XAMPP) or any OS that can run Python 3.11+ and Node 18+
- **MySQL** — e.g. XAMPP MySQL on `127.0.0.1:3306`
- **Python 3.11+** with `venv`
- **Node.js 18+** and npm
- **Groq API key** — [https://console.groq.com/](https://console.groq.com/) (free tier has TPM limits)
- **Redis** (optional for future Celery/queue features; URL is in `.env` but the core SOW path runs in-process)

---

## Project structure

```
AgentVishal/
├── README.md                 ← this file
├── package.json              ← root scripts (delegates to frontend/)
├── backend/
│   ├── app/                  ← FastAPI application
│   │   ├── agents/           ← SOW + Excel structure extraction
│   │   ├── exporters/        ← Excel workbook builder
│   │   ├── services/         ← SOW pipeline orchestration
│   │   └── api/routes/       ← REST + SSE endpoints
│   ├── data/
│   │   ├── uploads/          ← requirement file uploads
│   │   └── exports/          ← generated .xlsx per project
│   ├── .env                  ← create from .env.example (not committed)
│   ├── .env.example
│   ├── requirements.txt
│   └── run-api.ps1           ← start API on port 8000
└── frontend/
    ├── src/app/              ← Next.js App Router pages
    ├── .env.local            ← copy from .env.local.example
    └── package.json          ← dev server on port 3001
```

---

## Setup

### 1. Database (MySQL)

1. Start **MySQL** (XAMPP Control Panel → MySQL → Start).
2. Create the database (phpMyAdmin or CLI):

```sql
CREATE DATABASE IF NOT EXISTS ba_agent CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

3. Default connection in `backend/.env.example`:

```env
DATABASE_URL=mysql+aiomysql://root:@127.0.0.1:3306/ba_agent
```

Adjust `root`, password, host, or port if your XAMPP MySQL differs.

Tables are created automatically on API startup when `DATABASE_INIT_ON_STARTUP=true`.

### 2. Backend (FastAPI)

```powershell
cd backend

# Virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Optional: PDF/OCR/Chroma extras
# pip install -r requirements-ai.txt

# Configuration
copy .env.example .env
# Edit .env — at minimum set GROQ_API_KEY=gsk_...
```

**Important `backend/.env` values:**

| Variable | Purpose |
|----------|---------|
| `GROQ_API_KEY` | **Required** for SOW and Excel extraction |
| `GROQ_MODEL` | SOW model (default `llama-3.3-70b-versatile`) |
| `GROQ_EXCEL_MODEL` | Optional; e.g. `llama-3.1-8b-instant` for Excel JSON (helps TPM on free tier) |
| `GROQ_POST_SOW_COOLDOWN_SECONDS` | Pause between SOW and Excel LLM calls (default `4`; use `30` if rate-limited) |
| `GROQ_RATE_LIMIT_MAX_RETRIES` | Auto-retry on 429 / TPM errors (default `8`) |
| `GROQ_HTTP_TRUST_ENV` | Set `false` on Windows if proxy/DNS errors reach Groq |
| `CHROMA_ENABLED` | `false` = lexical RAG (recommended on Windows); `true` = Chroma vectors |

On first start, if no users exist, a bootstrap account is created (disable in production):

- Email: `dev@localhost`
- Password: `devpassword123`

*(API routes currently do not enforce JWT; login UI redirects to projects.)*

### 3. Frontend (Next.js)

```powershell
cd frontend
npm install
copy .env.local.example .env.local
```

`frontend/.env.local`:

```env
NEXT_PUBLIC_API_URL=http://127.0.0.1:8000
```

Optional: `NEXT_PUBLIC_API_TIMEOUT_MS=120000` for long SOW runs.

---

## Running the application

Use **two terminals**.

**Terminal 1 — API**

```powershell
cd backend
.\run-api.ps1
```

- Swagger UI: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- Health: [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)

**Terminal 2 — UI**

```powershell
cd frontend
npm run dev
```

- Workspace: [http://127.0.0.1:3001](http://127.0.0.1:3001)

From repo root you can also run: `npm run dev` (same as `frontend` dev server).

---

## How to use the agent (end-to-end)

### 1. Create a project

1. Open [http://127.0.0.1:3001/projects](http://127.0.0.1:3001/projects).
2. Click **New project** and fill in name, client, industry, and type.

### 2. Add requirements

Open the project workspace:

| Tab | What to do |
|-----|------------|
| **Requirements** | Paste BRD notes, user stories, scope bullets, or constraints into the **notes** field. Save. This is the **primary evidence** for Understanding and Figma screen inference. |
| **Uploads** | Upload PDFs, Word exports, spreadsheets, or text files. Text is merged into the requirements corpus for generation. |

The more concrete the notes (e.g. “homepage, login, registration, product listing, checkout”), the better **Figma UX** rows and **milestones** will match real scope.

### 3. Generate SOW + Excel

1. Go to **Agent pipeline** (or use the generate control on the workspace).
2. Optionally add **extra context** (one-off paste for this run only).
3. Click **Generate SOW** — the UI streams:
   - pipeline steps (`similarity_search` → `sow_generation` → `excel_generation` → …)
   - per-tool status (`llm.groq_completion`, `excel.extract_structure`, …)
   - log lines

4. When complete, open **SOW preview** for Markdown or **Download Excel**.

Generation typically takes **1–3 minutes** depending on scope and Groq load. Free-tier **TPM limits** may cause automatic retries and short waits; see [Groq rate limits](#groq-rate-limits-tpm) below.

### 4. Review outputs

**Markdown SOW** — sections such as executive summary, scope, deliverables, assumptions, and risks.

**Excel workbook** sheets:

| Sheet | Content |
|-------|---------|
| Summary | Project, client, **order-of-magnitude hours**, row counts |
| Understanding | Analyst insights from **uploads/notes first**, then SOW; bullets as child rows |
| Requirements | Traceability from the requirements pack |
| Admin backend | Modules with merged parent rows + detail lines |
| Frontend | Pages/surfaces with hierarchical detail |
| Figma UX | **One row per inferred screen** (login, PDP, blog, etc.) from requirements keywords |
| Milestones | Three phases with **real** admin/frontend names and deliverable lines |
| Risks / Dependencies / Client questions | Structured lists |
| SOW Markdown | Full reference copy |

Hours are **heuristic + model-derived**, not a fixed “1000” placeholder; suspicious ~1000 values from the model are replaced using scope size.

---

## API reference (common calls)

All routes are under `/api`. Interactive docs: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/projects` | Create project |
| `GET` | `/api/projects` | List projects |
| `PATCH` | `/api/projects/{id}` | Update notes/metadata |
| `POST` | `/api/projects/{id}/uploads` | Upload requirement file |
| `POST` | `/api/projects/{id}/sow/generate` | Sync SOW + Excel |
| `POST` | `/api/projects/{id}/sow/generate-stream` | SSE stream (used by UI) |
| `GET` | `/api/projects/{id}/sow/latest` | Latest Markdown SOW |
| `GET` | `/api/projects/{id}/sow/latest/xlsx` | Download latest Excel |
| `GET` | `/api/projects/{id}/pipeline` | Pipeline step status |
| `GET` | `/api/projects/{id}/logs` | Agent logs |
| `GET` | `/api/llm/status` | Groq configured? |
| `GET` | `/api/agents/tool-registry` | Agents + tools for UI |

**SSE generate example** (optional, for integrators):

```http
POST /api/projects/1/sow/generate-stream
Content-Type: application/json

{"extra_context": "Optional one-off scope note"}
```

Events include `run_started`, `step`, `tool`, `log`, `run_complete`, and `error`.

---

## Groq rate limits (TPM)

On the **on-demand** tier, Groq enforces **tokens per minute**. This app makes **two large LLM calls** per run (SOW + Excel JSON), which can trigger errors like:

`Rate limit reached for model llama-3.3-70b-versatile … Limit 12000 TPM`

**Built-in mitigations:**

- Automatic **retry** with wait time parsed from Groq’s “try again in Ns” message
- **Cooldown** between SOW and Excel calls (`GROQ_POST_SOW_COOLDOWN_SECONDS`)
- Smaller Excel context and `max_tokens` cap for extraction
- Optional separate model for Excel: `GROQ_EXCEL_MODEL=llama-3.1-8b-instant`

**Recommended `.env` tweaks if limits persist:**

```env
GROQ_EXCEL_MODEL=llama-3.1-8b-instant
GROQ_POST_SOW_COOLDOWN_SECONDS=35
GROQ_RATE_LIMIT_MAX_RETRIES=12
```

For higher throughput, upgrade the Groq org tier at [console.groq.com/settings/billing](https://console.groq.com/settings/billing).

---

## Knowledge base

Curated BA/SOW segments live in `backend/app/knowledge/`. By default **`CHROMA_ENABLED=false`** uses a portable lexical ranker (no ONNX). Set `CHROMA_ENABLED=true` after installing `requirements-ai.txt` to use Chroma vector search.

Browse catalog stats: `GET /api/knowledge/stats` and `GET /api/knowledge/catalog`.

---

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| `Cannot reach API at http://127.0.0.1:8000` | Start `backend/run-api.ps1`; check `NEXT_PUBLIC_API_URL` in `frontend/.env.local`. |
| MySQL connection errors | Start XAMPP MySQL; verify `DATABASE_URL` and that database `ba_agent` exists. |
| `GROQ_API_KEY is not set` | Set key in `backend/.env`; restart API. |
| Groq DNS / `getaddrinfo` on Windows | Set `GROQ_HTTP_TRUST_ENV=false` in `backend/.env`. |
| Empty or generic Excel rows | Add detailed **notes** and uploads; regenerate. |
| Request timeout in UI | Increase `NEXT_PUBLIC_API_TIMEOUT_MS`; wait for Groq retries to finish. |
| Port 3001 in use | `npm run dev:3000` or stop the other process. |

---

## Development notes

- **Backend entry:** `app.main:app` (Uvicorn)
- **Config:** `backend/.env` (loaded from `backend/` directory, not CWD)
- **Exports path:** `backend/data/exports/<project_id>/`
- **Optional AI stack:** `pip install -r requirements-ai.txt` for LangGraph/Chroma/PDF tooling

---

## License

Private / internal use unless otherwise specified by the repository owner.
