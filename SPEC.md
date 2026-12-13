# CoverFlow — Technical Specification

## 1. System Goal
An Insurtech policy intelligence and claims-triage platform built with FastAPI, React/TypeScript, and Multi-Provider Structured Outputs (OpenAI `gpt-4o-mini`, Gemini `gemini-2.5-flash`, and deterministic Offline Fallback).
The system ingests Israeli insurance policy PDFs and scanned images, extracts structured coverage rules with Human-in-the-Loop verification, answers coverage questions grounded in RAG-retrieved policy clauses with verbatim citation verification, analyzes multi-policy portfolios for overlaps and gaps, and triages incoming claims for operations teams.

## 2. Core Architectural Principle: Deterministic vs. Probabilistic Split
- **Probabilistic Layer (`llm_service.py` + `rag_service.py` + `citation_verifier.py`):**
  - Multimodal document ingestion (`pypdf` + Vision OCR for scanned PDFs/images).
  - Per-page chunking and vector retrieval (`text-embedding-3-small`, `gemini-embedding-001`, or offline TF vectors).
  - Chain-of-Thought (`reasoning_steps`) coverage analysis, verbatim `[עמוד X]` citation verification, claim categorization, missing-document detection, and cross-policy overlap/gap analysis.
- **Deterministic Layer (`calculator.py`):**
  - Policy validity window checks (`start_date <= incident_date <= expiration_date`).
  - Health insurance waiting period checks (`waiting_period_days`), Apartment water-damage deductibles (`water_damage_deductible_ils`), and young driver (< 24) eligibility & extra deductible rules.
  - Missing-context warnings (`missing_context_warnings`) and step-by-step explainable Hebrew calculation breakdown (`calculation_steps`).
  - **Hard-Stop Override:** Deterministic eligibility failures override any LLM recommendation and force `rejected_hard_stop` with `0` payout.

## 3. API Endpoints
- `GET /health` — Service health check.
- `POST /api/policies/seed-demo` & `POST /api/policies/seed-second-demo` — Seed realistic Hebrew policies for immediate testing and cross-policy comparison.
- `POST /api/policies/extract-preview` & `POST /api/policies/confirm` — Human-in-the-Loop policy extraction preview and user-verified persistence.
- `POST /api/policies/upload` — Direct PDF/image extraction and persistence to SQLite.
- `GET /api/policies` — List stored policies.
- `POST /api/policies/{policy_id}/ask` — Grounded RAG coverage Q&A with CoT reasoning, citation verification, and deterministic deductible breakdown.
- `POST /api/policies/cross-analyze` — Multi-policy overlap detection, coverage gap analysis, and deterministic annual savings aggregation.
- `POST /api/claims/triage` — Automated claim classification + deterministic eligibility hard-stop override.
- `GET /api/audit-logs` & `GET /api/audit-logs/summary` — FinOps observability log and aggregated token/cost/ROI telemetry.

## 4. Completed Roadmap
- [x] Commit 1: Repository initialization & `.gitignore`
- [x] Commit 2: `SPEC.md`, backend dependencies, and Pydantic v2 data contracts (`schemas.py`)
- [x] Commit 3: Deterministic financial & eligibility engine (`calculator.py`) + unit tests
- [x] Commit 4: SQLite persistence (`database.py`) & PDF page extractor (`pdf_service.py`)
- [x] Commit 5: Gemini Structured Outputs service (`llm_service.py`) with offline fallback
- [x] Commit 6: FastAPI endpoints (`main.py`) + end-to-end API tests
- [x] Commit 7: React + TypeScript RTL frontend (`frontend/`)
- [x] Commit 8: Docker Compose & interview-ready `README.md`
- [x] Commit 9: RAG chunking, embeddings retrieval, and automated citation verification (`rag_service.py`, `citation_verifier.py`)
- [x] Commit 10: Multimodal Vision OCR, async AI calls, and Health/Apartment deterministic rules
- [x] Production Upgrade 1: Human-in-the-Loop (HITL) policy verification & missing-context warnings
- [x] Production Upgrade 2: Cross-Policy Overlap & Coverage Gap Analyzer
- [x] Production Upgrade 3: FinOps Token/Cost Telemetry & Operational ROI Dashboard
- [x] Production Upgrade 4: Quantitative 12-Case Hebrew AI Evaluation Suite (`backend/evals/`)
- [x] Multi-Provider Support: OpenAI (`gpt-4o-mini` + `text-embedding-3-small`) + Gemini (`gemini-2.5-flash`) + Offline Fallback
- [x] Explainability Upgrade: Chain-of-Thought `reasoning_steps`, `policy_identity` injection, and `calculation_steps` UI

## 5. Final Architecture Summary
CoverFlow pairs a **Multi-Provider Structured Outputs** pipeline (OpenAI GPT-4o-mini primary, Gemini 2.5 Flash secondary, and deterministic Hebrew Offline Fallback) with a **zero-hallucination deterministic rule engine** (`calculator.py`), **RAG + verbatim citation verification**, **HITL verification**, **cross-policy portfolio analysis**, **FinOps token/cost telemetry**, and an automated **12-case evaluation suite** backed by 32 `pytest` tests.
