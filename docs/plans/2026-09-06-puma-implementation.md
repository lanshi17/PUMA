> **SUPERSEDED（2026-09-29）**：这份 2026-09-06 的 implementation plan 描述的是**含 React/Vite 前端**的形态。
> PUMA 现已改为**仅后端交付**（Spring 入口 + Java SDK，无 web 入口），当前有效计划是
> [`2026-09-25-backend-only-api-sdk.md`](2026-09-25-backend-only-api-sdk.md)，
> 验收证据见 [`evidence/EVIDENCE-backend-only-api-sdk.md`](../../evidence/EVIDENCE-backend-only-api-sdk.md)。
> 本文档作为**历史记录**原样保留，其中的前端任务**不再执行**。

# PUMA Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Status:** completed
**Created:** 2026-09-06
**Completed:** 2026-09-09

**Goal:** Build an API-first prenatal ultrasound VQA research workbench and a reproducible data/evaluation pipeline.

**Architecture:** React talks to Spring Boot, which persists Q&A and proxies Python research operations. FastAPI calls an OpenAI-compatible multimodal endpoint and manages versioned local data and evaluation artifacts.

**Tech Stack:** React 19, Vite, TypeScript, Spring Boot 4.1.1, Java 21+, H2/PostgreSQL, Python 3.12, FastAPI, httpx, Pillow, pytest.

---

### Task 1: Define contracts and repository layout

Create `docs/api-contract.md`, `.env.example`, `README.md`, `compose.yaml`, `Makefile`. Establish lowercase snake_case fields between all services. Store generated datasets and artifacts outside Git. Review the approved scope before delegating independent directories.

### Task 2: Python data preparation

Create `pipeline/puma_data/` and `pipeline/tests/test_data.py`. Implement catalog, resumable downloads, safe extraction, source adapters, auditable relevance filtering, duplicate/group isolation and JSONL split manifests. Test same-image/group isolation, official split conflicts, unknown labels and keyword false positives. Run `uv run --project pipeline pytest pipeline/tests/test_data.py`. Download HC18, metadata/annotations for user sources, and selected relevant text/PMC images; record every actual success/failure and extraction count.

### Task 3: Python inference and evaluation

Create `pipeline/puma/` and `pipeline/tests/test_pipeline.py`. Add strict request validation, safe image loading, provider timeout/retry controls, three strategies, training-only retrieval and persisted asynchronous evaluations. Test malformed/oversized images, unconfigured provider, inference payload exclusion of labels, held-out retrieval isolation, selection lock and scoring. Run `uv run --project pipeline pytest`.

### Task 4: Spring Boot business service

Create `backend/pom.xml`, `backend/src/main/`, `backend/src/test/`, `backend/Dockerfile`. Implement image forwarding, persistent Q&A history, dataset and experiment endpoints with bounded timeouts and consistent errors. Test valid/invalid requests and downstream failures. Run `mvn -f backend/pom.xml test` and package.

### Task 5: React application

Create `frontend/package.json`, `frontend/src/`, `frontend/Dockerfile`, `frontend/nginx.conf`. Implement a Chinese research workbench with accessible upload/question controls, status/errors, image preview, answer evidence/stages, source/split tables, and experiment execution/results. Keep displayed statistics derived from APIs. Run `npm --prefix frontend run build`; inspect desktop/mobile and execute browser workflow checks.

### Task 6: Integration and verification

Launch Python and Java, verify health/data/error/history endpoints, run browser smoke, inspect split provenance and check Git diff. Document exact dataset counts and operational limitations in `docs/data-audit.md` and `README.md`. Preserve missing API credentials as a clear runtime configuration requirement; mock API tests verify engineering only and do not yield scientific results. Review against the approved design, then review reliability/security, fix material findings and rerun affected checks.
