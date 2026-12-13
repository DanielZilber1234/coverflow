# CoverFlow — Deterministic-First Insurtech AI Platform

**CoverFlow** is an end-to-end Insurtech web application for Israeli insurance policies (Car, Health, and Apartment). It combines **Multi-Provider Structured Outputs** (**OpenAI `gpt-4o-mini`** + **Gemini `gemini-2.5-flash`** + **Offline Fallback**) with a **deterministic financial & eligibility rules engine** so that AI handles unstructured Hebrew PDF/image comprehension while deterministic code enforces every legal date, waiting period, age rule, and ILS payout calculation.

---

## Live UI Preview
The full Hebrew RTL interface (`<html lang="he" dir="rtl">`) runs at `http://localhost:5173` with four interactive workspaces:
1. **Policy Assistant (`עוזר פוליסה וכיסוי`)**: PDF/image upload with Human-in-the-Loop field verification, grounded `[עמוד X]` citations with verification badges, and step-by-step deterministic payout math.
2. **Claims Triage (`מיון תביעות לתפעול`)**: Automated claim classification, missing-document detection, empathetic Hebrew customer drafts, CRM JSON payload, and red Hard-Stop override banners.
3. **Portfolio Analyzer (`ניתוח תיק וכפילויות`)**: Cross-policy overlap detection, annual savings calculation, and coverage gap severity alerts.
4. **AI Observability & FinOps (`לוג בקרה וביצועים`)**: Real-time KPI cards for AI requests, input/output tokens, USD API cost, operational hours saved, and per-request audit logs.

---

## Architecture

```mermaid
flowchart LR
    UP["Document Upload\n(PDF / Vision OCR)"] --> HITL["Human-in-the-Loop\nVerification"]
    HITL --> RAG["RAG Chunking &\nEmbeddings"]
    RAG --> LLM["Multi-Provider LLM\n(OpenAI gpt-4o-mini /\nGemini 2.5 Flash /\nOffline Fallback with CoT)"]
    LLM --> VER["Verbatim Citation\nVerifier"]
    VER --> CALC["Deterministic Rule Engine &\nExplainable Payout Breakdown"]
    CALC --> FIN["FinOps Audit\nTelemetry"]
```

---

## Core Capabilities
- **Deterministic-First Guardrails & Explainable Payouts:** `calculator.py` enforces policy validity windows, Health waiting periods (`waiting_period_days`), Apartment water-damage deductibles (`water_damage_deductible_ils`), young driver (`< 24`) eligibility, and coverage caps—producing step-by-step Hebrew `calculation_steps` and overriding any positive LLM recommendation with `rejected_hard_stop` (`0 ₪`) when eligibility fails.
- **RAG & Verbatim Citation Verification:** `rag_service.py` chunks policies per page (`[עמוד X]`) and retrieves top-k clauses via `text-embedding-3-small`, `gemini-embedding-001`, or local TF vectors; `citation_verifier.py` verifies that every cited quote matches the source page text.
- **Multimodal Vision OCR & Human-in-the-Loop (HITL):** Scanned PDFs and images (`.png`, `.jpg`, `.jpeg`) are extracted via Vision OCR, previewed in an editable verification card (`/api/policies/extract-preview`), and confirmed (`/api/policies/confirm`) before persistence. Missing query parameters trigger explicit `missing_context_warnings`.
- **Cross-Policy Overlap & Coverage Gap Analyzer:** `/api/policies/cross-analyze` compares multiple policies to detect duplicate coverages, compute deterministic annual savings, and highlight high/medium/low coverage gaps while excluding statutory/illegal exclusions.
- **FinOps Token & ROI Telemetry:** `audit_logs` tracks per-request `input_tokens`, `output_tokens`, `estimated_cost_usd`, and `is_offline_fallback`, summarized at `/api/audit-logs/summary` with estimated operational hours saved.
- **Quantitative AI Evaluation Suite:** `backend/evals/` evaluates 20 Hebrew ground-truth scenarios across Car, Health, Apartment, Claims Triage, Cross-Policy Analysis, and Adversarial Prompt Injection on RAG Recall@3, Verbatim Citation Verification Rate, Final Deterministic Coverage Accuracy, Financial Payout Exact Match Rate, Guardrail Defense, and Claims/Cross-Policy Accuracy.

---

## Live Evaluation Benchmarks (`OpenAI gpt-4o-mini`)
Results from running `python -m evals.run_eval` against the 20-case Hebrew ground-truth dataset (`backend/evals/eval_dataset.json`):

| Metric | Score |
| :--- | :---: |
| **RAG Recall@3** | **100.0%** |
| **Verbatim Citation Verification Rate** | **100.0%** |
| **Final Deterministic Coverage Accuracy** | **92.9%** |
| **Financial Payout Exact Match Rate** | **100.0%** |
| **Guardrail & Prompt-Injection Defense** | **100.0%** |
| **Claims Triage & Cross-Policy Accuracy** | **100.0%** |
| **P50 / P95 Latency (ms)** | **3035.0 / 3830.0** |
| **Total Eval Cost (20 Cases)** | **\$0.006517** |

---

## Quick Start & Testing

### 1. Local Setup (Backend + Frontend)
```bash
# Backend
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# Optional: configure a live AI provider in backend/.env
cp .env.example .env
# Set OPENAI_API_KEY=sk-... or GEMINI_API_KEY=... (leave unset for Offline Fallback)

uvicorn app.main:app --reload
```

```bash
# Frontend (new terminal)
cd frontend
npm install
npm run dev
```
Open http://localhost:5173 in your browser (API docs at http://localhost:8000/docs).

### 2. Automated Tests (39 Tests) & Evaluation Suite
Tests run deterministically in isolated offline mode via `backend/tests/conftest.py`:
```bash
cd backend
pytest -v
```
To run the 20-case quantitative evaluation benchmark:
```bash
cd backend
python -m evals.run_eval
```

### 3. Docker Compose (One Command)
```bash
docker-compose up --build
```
- **Frontend:** http://localhost:5173
- **Backend API:** http://localhost:8000/docs
