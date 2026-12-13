# CoverFlow — Technical Specification

## 1. System Goal
An Insurtech policy intelligence and claims-triage platform built with FastAPI, React/TypeScript, and Gemini Structured Outputs.
The system ingests Israeli insurance policy PDFs, extracts structured coverage rules, answers coverage questions grounded strictly in policy clauses, and triages incoming claims for operations teams.

## 2. Core Architectural Principle: Deterministic vs. Probabilistic Split
- **Probabilistic Layer (`llm_service.py`):**
  - Unstructured PDF clause comprehension and structured metadata extraction (`PolicyIdentity`).
  - Semantic clause matching and plain-Hebrew explanation with exact page citations (`[עמוד X]`).
  - Claim categorization, missing-document detection, and Hebrew customer draft generation.
- **Deterministic Layer (`calculator.py`):**
  - Policy validity window checks (`start_date <= incident_date <= expiration_date`).
  - Young driver (< 24) eligibility and extra deductible rules.
  - Exact deductible and net payout calculation in ILS.
  - **Hard-Stop Override:** Deterministic eligibility failures override any LLM recommendation and force `rejected_hard_stop` with `0` payout.

## 3. Planned API Endpoints
- `GET /health` — Service health check.
- `POST /api/policies/seed-demo` — Seeds a realistic Hebrew car insurance policy for immediate testing.
- `POST /api/policies/upload` — Extracts text per page from a PDF and saves structured `PolicyIdentity` to SQLite.
- `GET /api/policies` — Lists stored policies.
- `POST /api/policies/{policy_id}/ask` — Grounded coverage Q&A + deterministic deductible breakdown.
- `POST /api/claims/triage` — Automated claim classification + deterministic eligibility override.
- `GET /api/audit-logs` — Observability log of AI latency, confidence scores, and decisions.

## 4. Incremental Commit Roadmap
- [x] Commit 1: Repository initialization & `.gitignore`
- [x] Commit 2: `SPEC.md`, backend dependencies, and Pydantic v2 data contracts (`schemas.py`)
- [x] Commit 3: Deterministic financial & eligibility engine (`calculator.py`) + unit tests
- [x] Commit 4: SQLite persistence (`database.py`) & PDF page extractor (`pdf_service.py`)
- [x] Commit 5: Gemini Structured Outputs service (`llm_service.py`) with offline fallback
- [x] Commit 6: FastAPI endpoints (`main.py`) + end-to-end API tests
- [x] Commit 7: React + TypeScript RTL frontend (`frontend/`)
- [x] Commit 8: Docker Compose & interview-ready `README.md`
