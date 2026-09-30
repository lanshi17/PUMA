> **SUPERSEDED（2026-09-29）**：这份 2026-09-06 的 architecture 描述的是**含 React/Vite 前端**的形态。
> PUMA 现已改为**仅后端交付**（Spring 入口 + Java SDK，无 web 入口），当前有效计划是
> [`2026-09-25-backend-only-api-sdk.md`](2026-09-25-backend-only-api-sdk.md)，
> 验收证据见 [`evidence/EVIDENCE-backend-only-api-sdk.md`](../../evidence/EVIDENCE-backend-only-api-sdk.md)。
> 本文档作为**历史记录**原样保留，其中的前端任务**不再执行**。

# PUMA design — approved 2026-09-06

**Status:** completed (approved architecture, implemented 2026-09-09)

PUMA (Prenatal Ultrasound Multimodal Assistant) is a research workbench for prenatal ultrasound visual question answering. The user approved this architecture and chose an OpenAI-compatible multimodal API for the first implementation. An RTX 5060 Ti with 16 GB VRAM is available for later local-model experiments; no local training is claimed by this release.

## Architecture

React + Vite + TypeScript provides image Q&A, dataset inspection and experiment comparison. Spring Boot 4.1.1 owns public business APIs and persisted question history, and calls a private Python FastAPI service. Python owns image validation, multimodal API calls, retrieval, bounded Agent execution, dataset preparation and experiment artifacts. Secrets live in server-side environment variables. Development binds services to localhost; Docker publishes only the business/UI ports on localhost.

The three comparable strategies are `direct_vqa`, `rag_vqa` and `staged_agent`. All use the configured multimodal model, identical image input and frozen data. The staged variant performs visual observation, retrieval and answer synthesis with evidence checks. It records stage summaries, references, latency and token usage, not private chain-of-thought. Missing API configuration returns an explicit error, never a fabricated answer.

## Data and evaluation

Sources are catalogued with URLs, provenance, observed license, actual download state and filtering outcomes. SLAKE and VQA-RAD are general-medical controls, not prenatal ultrasound. PMC-VQA supplies candidates that require image/caption domain review. Huatuo, MedDialog and Chinese medical dialogue data supply text retrieval resources only. FETAL_PLANES_DB and HC18 are supplemental prenatal image sources; label-derived questions are explicitly distinguished from native VQA and clinical expert gold.

Normalization produces JSONL records with source, ID, question, reference answer, image path, modality, domain, group ID, original split, assigned split and annotation provenance. Images from one patient/examination/article and duplicate images stay together. Preserve official tests, derive validation from official training where possible, otherwise target 70/15/15 by deterministic groups. Missing patient IDs are not invented. Knowledge retrieval uses training records only. Validation selects the strategy; a locked selection is required for final testing. Test labels never enter inference prompts or retrieval.

Report exact-match accuracy, normalized answer token F1, coverage/abstention, group counts, latency, token consumption, call count and paired group bootstrap uncertainty. Text scores do not constitute clinical correctness. Numeric HC questions require explicit units/pixel calibration; unlabelled official HC18 test records cannot be scored. No optimality claim is made without actual API experiments.

## First-release scope

Deliver runnable services, persistent Q&A history, source download/import/filter/split CLI, a real prepared dataset manifest, a browser data dashboard, validation comparison jobs and locked final test evaluation, deployment instructions, meaningful leakage/provider/API tests and end-to-end smoke checks. Full-model training is a later experiment, not required for API-first Agent comparison.
