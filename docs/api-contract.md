# PUMA service contract

Public Spring API prefix: `/api`; Python internal prefix: `/v1`. JSON fields are snake_case. Errors are HTTP errors with `{ "detail": "human-readable message" }`. All timestamps ISO 8601 UTC. IDs are strings.

## Health

`GET /api/health` returns `{status, service, pipeline: {status, provider_configured, model, strategies}}`. Python `GET /v1/health` returns `{status:"ok", service:"puma-pipeline", provider_configured:boolean, model:string, strategies:["direct_vqa","rag_vqa","staged_agent","tool_vqa"]}`. Health must not expose keys.

## Q&A

`POST /api/questions`: multipart `image` (PNG/JPEG/WebP, <=10 MiB), `question` (1..2000 chars), `strategy` (`direct_vqa|rag_vqa|staged_agent|tool_vqa`, default `staged_agent`). Spring validates and sends JSON to Python `POST /v1/answer`: `{question, strategy, image_base64, image_mime}`. No client-supplied filesystem paths. `tool_vqa` runs the CV head-circumference measurement tool before the model call; without trained weights the endpoint answers along the tool-less path (the durable-experiment 503 gate below is the strict path).

Python response: `{answer:string, abstained:boolean, limitations:string[], evidence:[{id,source,text,score}], stages:[{name,status,summary,latency_ms}], metrics:{latency_ms,prompt_tokens,completion_tokens,total_tokens,calls}, strategy, model}`. Spring persists successful requests and adds `{id, question, image_name, created_at}`. `GET /api/questions` returns an array of the newest 50 history items (same response structure; image bytes need not be stored). Failed calls return errors, never success-shaped placeholder answers.

## Data

`GET /api/datasets` proxies `GET /v1/datasets`: `{sources:[{id,name,modality,role,url,license,status,notes,downloaded_bytes}], summary:{total,train,validation,test,groups,by_domain}, manifest_version:string|null, warnings:string[]}`. Missing generated data yields truthful zero counts.

`GET /api/datasets/records?split=validation&limit=20` proxies Python; returns `{records:[{id,source,question,answer,domain,split,group_id,image_path,annotation_type}], total}`. Image paths are relative metadata, not URL inputs. A fixed-root image endpoint `GET /api/datasets/image?record_id=...` proxies Python `GET /v1/datasets/image?record_id=...` for previews.

## Experiments

`GET /api/experiments` proxies `/v1/experiments`: array of runs, newest first.

`POST /api/experiments` proxies `/v1/experiments` JSON `{split:"validation"|"test", strategies:[...] (1..4 of `direct_vqa|rag_vqa|staged_agent|tool_vqa`), limit:1..200, selection_id?:string}`. Returns HTTP 202 `{id,status:"queued"|"running",split,created_at,strategies,limit}`. Background Python task writes durable artifacts. Unconfigured provider returns 503 before enqueue; a request containing `tool_vqa` without CV measurement weights also returns 503 before enqueue (never a silent tool-less run). Test requires selection_id locked on validation, and executes only its selected strategy on the exact frozen dataset/model configuration. The config fingerprint includes the measurement-tool model ID (`"unavailable"` when absent), so tool-equipped and tool-less runs never share a fingerprint.

`GET /api/experiments/{id}` proxies Python: `{id,status,split,created_at,strategies,limit,progress:{completed,total}, results:[{strategy,n,groups,exact_match,token_f1,contains_match,reference_coverage,coverage,mean_latency_ms,total_tokens,calls,errors,transport_errors}], error?:string, recommendation?:string, manifest_version, model}`. `contains_match` and `reference_coverage` are deterministic word-surface signals from scoring v3 (see `puma.scoring`): whether the reference's content tokens (after the zh↔en phrase-alias table) are contained in / covered by the prediction. They are reported per strategy and per annotation-type slice; they never enter estimator inputs or locking decisions. Status is queued/running/completed/failed/interrupted. No artificial result rows. Transient provider failures (connect timeout, exhausted 429/5xx retries, per-question 240 s cap) are recorded with `censored:true` on the prediction row and counted in `transport_errors`; they are excluded from scored means, coverage and paired deltas, and do not count as call errors. Deterministic failures (auth, malformed request, unusable model output) remain `errors` and block selection. A strategy is selectable only with `errors == 0` and `transport_errors <= 5%` of sampled items.

`POST /api/experiments/{id}/select` body `{strategy:string}` locks a completed validation result, returns `{selection_id,strategy,manifest_version,model}`. Store separately, never infer permission to tune on test.

## Files shared with data preparation

`PUMA_DATA_DIR` defaults to repository `data`. Normalized manifest: `data/processed/records.jsonl` and `data/processed/manifest.json`. Each record: `{id,source,question,answer,image_path:string|null,modality,domain,group_id,official_split:string|null,split:"train"|"validation"|"test"|"official_test_unlabeled"|"quarantine",annotation_type,provenance:object}`. `image_path` is relative to data root. Domains: prenatal_visual, general_medical_visual, obstetric_text, general_medical_text. `annotation_type`: native_vqa, label_derived, source_text. No uncertain prenatal keyword candidate belongs in prenatal_visual without provenance confirmation.

Manifest: `{version,created_at,counts:{total,train,validation,test,groups,by_domain},sources:[...],warnings:[],split_policy:object}`. Version is a content hash of normalized records/configuration. Store experiments under `data/experiments`.

The serving API's `manifest_version` is a verified snapshot hash over the actual JSONL bytes, actual image content hashes, preparation version and split policy. `prepared_manifest_version` separately exposes `manifest.json.version` so a preparation manifest can be traced to its runtime verification. Image contents are verified again against the run snapshot before inference; replacing an image or editing split policy invalidates selections even when the JSONL is unchanged.

## Offline analysis sidecars (not served)

`python -m puma.rescore` writes, per frozen run, to `data/analysis/rescoring/`: `<run_id>.jsonl` (recomputed v3 fields per prediction row plus joined `question`, `judge_label`, `judge_reason`, `judge_model`; frozen prediction files are never modified), `<run_id>.summary.json` (per strategy/annotation-type slice: `low_f1_rows`, `low_f1_abstained`, `low_f1_judged`, `low_f1_scoring_artifacts`, `artifact_share_of_low_f1`, `low_f1_semantic_misses`), and with `--blind` `<run_id>.blind.csv` (utf-8-sig, reviewer-facing; model answer and reference shuffled per row by a SHA-256 seed of record_id+strategy) plus `<run_id>.blind_key.json` (de-anonymisation key, mode 0600, never distributed with the CSV). `python -m puma_data measure-hc18` writes `data/analysis/hc18-measurement/per_image.jsonl` and `report.json`. Sidecars are derived analysis products: deleting them is safe, regenerating is deterministic except for judge/blind-shuffle randomness.

The serving layer never reads `data/analysis`; it is excluded from `manifest_version` snapshots and from experiment locking.
