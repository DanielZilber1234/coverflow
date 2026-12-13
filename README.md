# CoverFlow — AI Policy Intelligence & Claims Triage

**CoverFlow** is an end-to-end Insurtech web application for Israeli insurance policies. It combines **Gemini Structured Outputs** for unstructured Hebrew PDF comprehension and claims classification with a **deterministic financial & eligibility rules engine** that enforces hard-stops and exact ILS payout arithmetic.

---

## Business Problem
Insurance policy PDFs are dense, clause-heavy documents, while claims operations teams must rapidly validate policy dates, driver age eligibility, deductibles, and missing paperwork without risking LLM hallucinations on financial or legal rules.

CoverFlow solves this by strictly separating **probabilistic AI reasoning** from **deterministic business logic**:
- **Customer Policy Assistant:** Ingests policy PDFs (or a built-in Hebrew car insurance demo policy), extracts structured policy metadata, answers coverage questions with exact `[עמוד X]` page citations, and computes exact deductibles and payouts.
- **Claims Triage Dashboard:** Categorizes incoming claims, detects missing documents, drafts empathetic Hebrew customer replies, generates CRM-ready JSON, and enforces deterministic hard-stops.
- **AI Observability:** Logs endpoint latency (`ms`), confidence scores, and decision summaries to SQLite.

---

## Architecture: Probabilistic LLM vs. Deterministic Engine

```mermaid
flowchart LR
    UI["React + TypeScript RTL UI\n(Hebrew / Tailwind)"] --> API["FastAPI Backend\n(main.py)"]
    API --> PDF["PDF Page Extractor\n(pypdf -> [עמוד X])"]
    API --> LLM["Probabilistic LLM Layer\n(llm_service.py / Gemini 2.5 Flash\n+ Offline Fallback)"]
    API --> CALC["Deterministic Engine\n(calculator.py)"]
    CALC -->|"Date / Young Driver < 24\nHard-Stop Override"| OVERRIDE{"Hard-Stop?"}
    LLM -->|"Structured Pydantic Outputs\n& Grounded Citations"| OVERRIDE
    OVERRIDE -->|"Yes -> rejected_hard_stop (0 ₪)"| RESP["Validated API Response\n+ SQLite Audit Log"]
    OVERRIDE -->|"No -> LLM Decision + Exact Payout"| RESP
```

### Non-Negotiable Guardrails
1. **Hard-Stop Override:** If `calculator.py` detects an out-of-window incident date or an excluded young driver (`< 24`), `main.py` overrides any positive LLM recommendation and returns `rejected_hard_stop` with `0` ILS payout.
2. **Grounded Citations:** Coverage explanations cite extracted `[עמוד X]` page markers from the PDF text.
3. **Zero-Friction Offline Mode:** If `GEMINI_API_KEY` is unset or left as the placeholder, `llm_service.py` seamlessly falls back to realistic Hebrew structured outputs so the entire app and test suite run without external API keys.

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

## Connecting a Live Gemini API Key (Optional)
By default, CoverFlow runs in offline fallback mode if no key is provided. To enable live **Gemini 2.5 Flash** Structured Outputs:
1. Copy `backend/.env.example` to `backend/.env`.
2. Set your key:
   ```env
   GEMINI_API_KEY=your_actual_gemini_api_key
   DATABASE_PATH=./coverflow.db
   ```
3. Restart the backend (or run `docker-compose up --build`).

