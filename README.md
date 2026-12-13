# CoverFlow — AI Policy Intelligence & Claims Triage

**CoverFlow** is an end-to-end Insurtech web application for Israeli insurance policies. It combines **Multi-Provider Structured Outputs (OpenAI GPT-4o-mini + Gemini 2.5 Flash + Offline Fallback)** for unstructured Hebrew PDF comprehension and claims classification with a **deterministic financial & eligibility rules engine** that enforces hard-stops and exact ILS payout arithmetic.

---

## Business Problem
Insurance policy PDFs are dense, clause-heavy documents, while claims operations teams must rapidly validate policy dates, driver age eligibility, deductibles, and missing paperwork without risking LLM hallucinations on financial or legal rules.

CoverFlow solves this by strictly separating **probabilistic AI reasoning** from **deterministic business logic**:
- **Customer Policy Assistant:** Ingests digital or scanned policy PDFs/images (via `pypdf` + Gemini Vision OCR), retrieves relevant sections with RAG embeddings, extracts structured policy metadata, answers coverage questions with verified `[עמוד X]` page citations, and computes exact deductibles and payouts across Car, Health, and Apartment policies.
- **Claims Triage Dashboard:** Categorizes incoming claims, detects missing documents, drafts empathetic Hebrew customer replies, generates CRM-ready JSON, and enforces deterministic hard-stops.
- **AI Observability:** Logs endpoint latency (`ms`), confidence scores, and decision summaries to SQLite.

---

## Architecture: Probabilistic LLM vs. Deterministic Engine

```mermaid
flowchart LR
    UI["React + TypeScript RTL UI\n(Hebrew / Tailwind)"] --> API["FastAPI Backend\n(main.py)"]
    API --> PDF["PDF Page Extractor\n(pypdf -> [עמוד X])"]
    API --> LLM["Probabilistic Multi-Provider LLM\n(OpenAI GPT-4o-mini / Gemini 2.5 Flash\n+ Offline Fallback)"]
    API --> CALC["Deterministic Engine\n(calculator.py)"]
    CALC -->|"Date / Young Driver < 24\nHard-Stop Override"| OVERRIDE{"Hard-Stop?"}
    LLM -->|"Structured Pydantic Outputs\n& Grounded Citations"| OVERRIDE
    OVERRIDE -->|"Yes -> rejected_hard_stop (0 ₪)"| RESP["Validated API Response\n+ SQLite Audit Log"]
    OVERRIDE -->|"No -> LLM Decision + Exact Payout"| RESP
```

### Non-Negotiable Guardrails
1. **Hard-Stop Override:** If `calculator.py` detects an out-of-window incident date, an active Health waiting period (`waiting_period_days`), or an excluded young driver (`< 24`), `main.py` overrides any positive LLM recommendation and returns `rejected_hard_stop` with `0` ILS payout. It also applies Apartment-specific `water_damage_deductible_ils` rules deterministically.
2. **RAG & Automated Citation Verification:** `rag_service.py` chunks policies per page and retrieves top-k relevant clauses (`gemini-embedding-001` or offline TF vectors), while `citation_verifier.py` verifies every `[עמוד X]` citation against the source page text.
3. **Multimodal Vision OCR & Async AI:** Scanned PDFs and images (`.png`, `.jpg`, `.jpeg`) are automatically routed through `extract_text_with_vision` (`client.aio`), with a deterministic Hebrew fallback when `GEMINI_API_KEY` is unset.

---

## Production-Grade Guardrails & Evaluation
- **Human-in-the-Loop (HITL) Policy Verification:** `POST /api/policies/extract-preview` extracts policy metadata without persisting it, allowing operations or customers to review and edit deductibles/dates in the UI before confirming via `POST /api/policies/confirm`. Missing parameters (e.g., driver age or damage estimate) trigger explicit `missing_context_warnings`.
- **Cross-Policy Overlap & Gap Analyzer:** `POST /api/policies/cross-analyze` compares multiple policies in a portfolio to surface duplicate coverages, calculate deterministic annual savings (`₪`), and flag high/medium/low coverage gaps.
- **FinOps Token & ROI Telemetry:** `audit_logs` tracks per-request `input_tokens`, `output_tokens`, `estimated_cost_usd`, and `is_offline_fallback`, aggregated via `GET /api/audit-logs/summary` (including operational hours saved).
- **Quantitative AI Evaluation Suite:** `backend/evals/eval_dataset.json` contains 12 Hebrew ground-truth cases across Car, Health, and Apartment policies. Run the evaluator from `backend/`:
  ```bash
  python -m evals.run_eval
  ```
  Measures **RAG Recall@3**, **Deterministic Rule Accuracy (100% enforced)**, **Citation Verification Rate**, and **LLM Coverage Accuracy**, outputting `backend/evals/latest_eval_report.json`.

---

## Tech Stack & Project Structure
- **Backend:** Python 3.11+, FastAPI, Pydantic v2, SQLite (`sqlite3`), `pypdf`, `google-genai`, `pytest`, `httpx`.
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS v4, `lucide-react`.
- **Containerization:** Docker & Docker Compose (Nginx SPA serving for frontend).

```text
coverflow/
├── SPEC.md
├── README.md
├── docker-compose.yml
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── .env.example
│   ├── app/
│   │   ├── schemas.py        # Pydantic v2 data contracts
│   │   ├── database.py       # SQLite persistence & audit_logs
│   │   ├── pdf_service.py    # Page-marked PDF text extraction
│   │   ├── calculator.py     # Deterministic rules & payout math
│   │   ├── llm_service.py    # Gemini Structured Outputs + offline fallback
│   │   └── main.py           # FastAPI endpoints & hard-stop override
│   └── tests/                # 17 unit & E2E tests (pytest)
└── frontend/
    ├── Dockerfile
    ├── index.html            # <html lang="he" dir="rtl">
    └── src/
        ├── types.ts          # TypeScript mirror of Pydantic schemas
        ├── api.ts            # Typed Fetch client
        ├── App.tsx
        └── components/
            ├── PolicyAssistantTab.tsx
            ├── ClaimsTriageTab.tsx
            └── AuditLogsTab.tsx
```

---

## Quickstart

### Option 1: Docker Compose (One Command)
```bash
docker-compose up --build
```
- **Frontend (RTL Hebrew UI):** http://localhost:5173
- **Backend API & Swagger Docs:** http://localhost:8000/docs

### Option 2: Local Development

#### 1. Backend & Automated Tests (17 tests)
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# Run all 17 unit & end-to-end tests (works offline without GEMINI_API_KEY)
pytest -v

# Start FastAPI server (auto-seeds Hebrew demo policy on first startup)
uvicorn app.main:app --reload
```

#### 2. Frontend
```bash
cd frontend
npm install
npm run dev
```
Open http://localhost:5173 in your browser.

---

## Connecting a Live AI Provider (OpenAI or Gemini)
By default, CoverFlow runs in offline fallback mode if no API key is configured. Provider priority: **OpenAI (`gpt-4o-mini`)** -> **Gemini (`gemini-2.5-flash`)** -> **Offline Fallback**.
1. Copy `backend/.env.example` to `backend/.env`.
2. Set either `OPENAI_API_KEY` or `GEMINI_API_KEY`:
   ```env
   OPENAI_API_KEY=sk-your_actual_openai_api_key
   DATABASE_PATH=./coverflow.db
   ```
3. Restart the backend (or run `docker-compose up --build`).

