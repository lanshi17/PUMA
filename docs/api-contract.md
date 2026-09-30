# PUMA service contract

The machine-readable source of truth is [`docs/openapi/puma-v1.json`](openapi/puma-v1.json) (OpenAPI 3.1).
A backend test (`ApiContractTest`) fails the build when the documented METHOD+path set, the anonymous
routes, or the error-code enum drift away from the implementation. This document explains the intent
behind that contract.

Public Spring API prefix: `/api/v1`; Python internal prefix: `/v1` (never exposed to clients).
JSON fields are snake_case. All timestamps are ISO 8601 UTC. IDs are opaque strings.

## Errors

Every error response has the same three fields, and the same shape whether the failure came from this
service or from Python:

```json
{ "detail": "A valid bearer token is required", "code": "unauthorized", "status": 401 }
```

`detail` is safe to display but is not machine-readable. `code` is stable and is what clients branch
on. `status` repeats the HTTP status so a logged body is self-describing.

Every JSON request body is capped at 64 KiB, counted as it is read, so a caller cannot make the
service buffer an unbounded body on any route — including the anonymous token route. The cap is
advertised as a `413` on every operation that accepts JSON.

| `code` | Typical status | Meaning |
| --- | --- | --- |
| `invalid_request` | 400, 422 | Body, parameter or field failed validation |
| `unauthorized` | 401 | Missing, malformed, expired, tampered or policy-stale token |
| `ineligible_email` | 403 | Mailbox is not an allowed student mailbox |
| `not_found` | 404 | Unknown id, or an id owned by another mailbox |
| `method_not_allowed` | 405 | Wrong HTTP method |
| `payload_too_large` | 413 | JSON body over 64 KiB, image over 10 MiB, or multipart upload over 11 MiB |
| `unsupported_media_type` | 415 | Image is not PNG/JPEG/WebP by content type or signature |
| `upstream_error` | 502 | Python answered with an unusable payload |
| `upstream_unavailable` | 503, 504 | Provider not configured, tool weights missing, or Python unreachable/timeout |
| `internal_error` | 500 | Unexpected failure |

A transient failure never returns a success-shaped placeholder.

## Authentication

Access is limited to verified student mailboxes, because the workbench handles clinical images.

`POST /api/v1/auth/token` with `{"email": "zhang@stu.pku.edu.cn"}` returns
`{email, token, token_type: "Bearer", expires_at, policy}`. Send it back as
`Authorization: Bearer <token>`.

The token is a stateless HS256 JWT (`iss=puma`, `sub=email`, `iat`, `exp`, `jti`, `pol`). `pol` is a
fingerprint of the eligibility policy, so tightening the student-email rule invalidates every
previously issued token instead of silently grandfathering old ones.

### Revocation

`POST /api/v1/auth/revoke` revokes tokens server-side, so a leaked copy stops working before `exp`:

```sh
curl -s -X POST http://127.0.0.1:8080/api/v1/auth/revoke \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"scope":"mailbox"}'
# {"revoked":2,"scope":"mailbox"}
```

`scope` is `token` (default: only the presented token) or `mailbox` (every outstanding token of this
mailbox, i.e. "log out everywhere"). The identity is always taken from the token; any `email`/`sub` in
the body is ignored, so this cannot be used to revoke somebody else's access. Unknown scopes are `400`.
Revocation is idempotent, requires an authenticated caller, and touches two bounded tables: revoked
`jti`s (swept once their token would have expired anyway) and the ledger of currently outstanding
tokens that makes `scope=mailbox` exact. Turning it off (`PUMA_AUTH_REVOCATION_ENABLED=false`) makes
the endpoint answer `503` rather than pretend to revoke; in that mode cut access by rotating
`PUMA_AUTH_SECRET` or shortening `PUMA_AUTH_TOKEN_TTL_DAYS`. Every token now *must* carry `jti`: a
token without one could not be revoked, so it is rejected (`401`).

### Mailbox ownership (`puma.auth.ownership.mode`)

`PUMA_AUTH_OWNERSHIP_MODE` accepts exactly `off` and `code`; any other value (including an empty
one) refuses startup, because falling back to `off` would silently skip the ownership check.

By default (`off`) the mailbox name is trusted, which suits a deployment already gated by an
institutional proxy. With `mode=code` the caller must prove it can read the mailbox:

1. `POST /api/v1/auth/challenge` with `{"email": "..."}` (public route, same eligibility checks as
   `/token`) answers `202 {email, expires_at, delivery: "email"}` and mails a six-digit code. The code
   is never in the response - it is stored only as a salted SHA-256 digest, expires after
   `PUMA_AUTH_OWNERSHIP_CODE_TTL_MINUTES` (5), is single use, and allows
   `PUMA_AUTH_OWNERSHIP_MAX_ATTEMPTS` (5) wrong guesses; a mailbox may request
   `PUMA_AUTH_OWNERSHIP_MAX_CHALLENGES` (3) codes per `..._WINDOW_MINUTES` (15) window (`429` beyond).
2. `POST /api/v1/auth/token` with `{"email": "...", "code": "123456"}` then issues the token. A missing,
   wrong, expired, exhausted or already-used code is `401 unauthorized` with no further detail.

Delivery is `sink` (default: development only - a bounded in-memory store of the last 100 messages,
which deliberately keeps the plaintext code **out** of the application log unless
`PUMA_AUTH_OWNERSHIP_SINK_LOG_CODE=true` is set for local debugging) or `smtp`, the hand-written
JDK-socket client that speaks `EHLO`, optional `STARTTLS`, optional `AUTH LOGIN`, `MAIL FROM`,
`RCPT TO`, `DATA`, `QUIT` with timeouts, CR/LF rejected in every address and dot-stuffing in the body.
Configure it with `PUMA_AUTH_OWNERSHIP_SMTP_HOST/PORT/USERNAME/PASSWORD/FROM` and `..._START_TLS`;
`..._SMTP_TRUST_STORE` optionally pins a private CA instead of the JVM default trust store. STARTTLS
performs hostname verification (endpoint identification), so a certificate that chains to a trusted CA
but names a different host is refused. If sending fails, the challenge is deleted and the endpoint
answers `503`, so a code nobody received never becomes a usable code. Institutional SSO/OIDC is still
**not** implemented.

`GET /api/v1/auth/me` returns `{email, authenticated, policy}` (`email` is `null` for an anonymous
caller). `GET /api/v1/auth/policy` returns `{require_education_domain, student_label_prefixes,
allowed_email_domains, token_ttl_days}` so a client can explain the rule before a user tries.

Eligibility, in order:

1. If `allowed_email_domains` is set, the mailbox domain must match one of those suffixes (or the
   domain itself); this list replaces the generic rule below.
2. Otherwise the mailbox must sit under an education domain — the last two domain labels contain an
   `edu` or `ac` label (for example `stu.pku.edu.cn`, `uni.edu`) — unless
   `PUMA_AUTH_REQUIRE_EDU_DOMAIN=false`, which is documented as unsuitable for production.
3. And it must carry a student label: a domain label starting with one of
   `PUMA_AUTH_STUDENT_LABEL_PREFIXES` (default `stu,student`) that is *outside* the registrable domain,
   so `stu.pku.edu.cn` passes while `pku.edu.cn` and `student.example.edu` do not claim the same thing.

Domain must be lower case with valid labels, local part length ≤64, total length ≤254. A malformed
address is `400 invalid_request`; a well-formed but ineligible one is `403 ineligible_email`. The
checker never guesses eligibility from a display name, and by itself it verifies the *form* of the
mailbox only. Proof that the caller owns the mailbox is available through
`puma.auth.ownership.mode=code` (see above) but is **off by default**, and institutional SSO/OIDC is not
implemented at all - so a token from a default deployment is not proof of identity beyond this project.

Public routes, and only these, work without a token: `GET /api/v1/health`,
`POST /api/v1/auth/token`, `POST /api/v1/auth/challenge`, `GET /api/v1/auth/policy`. With `PUMA_AUTH_REQUIRED=false` the remaining
routes accept anonymous callers (and attribute their history to `anonymous@local`); a *present but
invalid* token is still rejected, so enabling auth later never silently reinterprets old tokens.

## Pagination

Collections use limit/offset and return a page object, never a bare array:

```json
{ "items": [], "total": 0, "limit": 20, "offset": 0 }
```

`total` is the count of all matching rows, not of this page. Ranges: questions
`limit` 1..100 (default 20), records `limit` 1..200 (default 20); `offset` 0..100000. Ordering is
deterministic for a fixed dataset (questions newest-first by `created_at` then id, records by
preparation order), so pages of a frozen dataset never repeat or skip rows. Inserts between two page
fetches shift offsets — de-duplicate on `id` when paging through a live history.

## Health

`GET /api/v1/health` (public) returns
`{status, service, pipeline: {status, provider_configured, model, strategies}}`. `status` is `ok` or
`degraded` when Python is unreachable. Python `GET /v1/health` returns
`{status:"ok", service:"puma-pipeline", provider_configured, model, strategies:["direct_vqa",
"rag_vqa","staged_agent","tool_vqa"]}`. Health never exposes keys.

## Strategies

`GET /api/v1/strategies` returns `{strategies:[{id, name, name_zh, description,
requires_measurement_weights}]}` for the four strategies below. Clients must read this list instead of
hardcoding it; `requires_measurement_weights` tells them whether `tool_vqa` can run on this deployment
(it returns 503 at request time when the CV weights are absent).

## Q&A

`POST /api/v1/questions`: multipart `image` (PNG/JPEG/WebP, ≤10 MiB), `question` (1..2000 chars after
trimming), `strategy` (`direct_vqa|rag_vqa|staged_agent|tool_vqa`, default `staged_agent`). Spring
validates the declared type and the magic-byte signature, then sends JSON to Python `POST /v1/answer`:
`{question, strategy, image_base64, image_mime}`. No client-supplied filesystem paths are accepted
anywhere. `tool_vqa` runs the CV head-circumference tool before the model call; in this interactive
route it degrades to the tool-less path when weights are missing (the durable-experiment gate below is
the strict path).

Success is `201 Created` with a `Location: /api/v1/questions/{id}` header and the answer body:

`{id, question, image_name, created_at, answer, abstained, limitations[], evidence:[{id,source,text,
score}], stages:[{name,status,summary,latency_ms}], metrics:{latency_ms,prompt_tokens,
completion_tokens,total_tokens,calls,usage_complete}, strategy, model,
measurement_tool_observation?}`

`GET /api/v1/questions?limit=&offset=` returns the caller's own page object (items are this same
structure). `GET /api/v1/questions/{id}` reads one record, `DELETE /api/v1/questions/{id}` returns
`204`. History is **per mailbox**: another mailbox's id answers `404 not_found`, not `403`, so the API
does not reveal whether a foreign id exists. A failed provider call never creates a record, and image
bytes are never stored by Spring. Ids match `[A-Za-z0-9_-]{1,64}` and are not guessable guarantees of
anything else.

## Data

`GET /api/v1/datasets` proxies `GET /v1/datasets`:
`{sources:[{id,name,modality,role,url,license,status,notes,downloaded_bytes}],
summary:{total,train,validation,test,groups,by_domain}, manifest_version, warnings[]}`. Missing
generated data yields truthful zero counts.

`GET /api/v1/datasets/records?split=&limit=&offset=` proxies Python and returns
`{records:[{id,source,question,answer,domain,split,group_id,image_path,annotation_type}], total,
limit, offset}`. `image_path` is relative metadata, never a URL input. `GET
/api/v1/datasets/image?record_id=...` proxies Python for previews and accepts only a `record_id`;
responses are capped at 10 MiB and containment checks live in Python.

## Experiments

`GET /api/v1/experiments` proxies `/v1/experiments` and returns the runs newest-first.

`POST /api/v1/experiments` proxies `/v1/experiments` with JSON
`{split:"validation"|"test", strategies:[...] (1..4), limit:1..200, selection_id?:string}` and returns
`202 Accepted` with `{id,status:"queued"|"running",split,created_at,strategies,limit}`. The body is
capped at 64 KiB including chunked requests. A background Python task writes durable artifacts. An
unconfigured provider returns 503 before enqueue; a request containing `tool_vqa` without CV
measurement weights also returns 503 before enqueue (never a silent tool-less run). A test run
requires a `selection_id` locked on validation. The config fingerprint includes the measurement-tool
model ID (`"unavailable"` when absent), so tool-equipped and tool-less runs never share a fingerprint.

`GET /api/v1/experiments/{id}` proxies Python:
`{id,status,split,created_at,strategies,limit,progress:{completed,total}, results:[{strategy,n,groups,
exact_match,token_f1,contains_match,reference_coverage,coverage,mean_latency_ms,total_tokens,calls,
errors,transport_errors,usage_complete,token_f1_ci95,numeric_n,numeric_within_2mm,numeric_mae_mm,
by_annotation_type}], comparisons:[{strategy,baseline,token_f1_delta,paired_group_ci95}], error?,
recommendation?, recommendation_basis?, manifest_version, model}`.
`contains_match` and `reference_coverage` are deterministic word-surface signals from scoring v3 (see
`puma.scoring`): whether the reference's content tokens (after the zh↔en phrase-alias table) are
contained in / covered by the prediction. They are reported per strategy and per annotation-type
slice; they never enter estimator inputs or locking decisions. Status is
`queued/running/completed/failed/interrupted`. No artificial result rows.

Transient provider failures (connect timeout, exhausted 429/5xx retries, per-question 240 s cap) are
recorded with `censored:true` on the prediction row and counted in `transport_errors`; they are
excluded from scored means, coverage and paired deltas, and do not count as call errors. Deterministic
failures (auth, malformed request, unusable model output) remain `errors` and block selection. A
strategy is selectable only with `errors == 0` and `transport_errors <= 5%` of sampled items.

`POST /api/v1/experiments/{id}/select` with `{strategy}` locks a completed validation result and
returns `{selection_id,strategy,manifest_version,model}`. Store it separately; never infer permission
to tune on test.

## Files shared with data preparation

`PUMA_DATA_DIR` defaults to repository `data`. Normalized manifest: `data/processed/records.jsonl`
and `data/processed/manifest.json`. Each record:
`{id,source,question,answer,image_path:string|null,modality,domain,group_id,official_split:string|null,
split:"train"|"validation"|"test"|"official_test_unlabeled"|"quarantine",annotation_type,
provenance:object}`. `image_path` is relative to the data root. Domains: prenatal_visual,
general_medical_visual, obstetric_text, general_medical_text. `annotation_type`: native_vqa,
label_derived, source_text. No uncertain prenatal keyword candidate belongs in prenatal_visual
without provenance confirmation.

Manifest: `{version,created_at,counts:{total,train,validation,test,groups,by_domain},sources:[...],
warnings:[],split_policy:object}`. Version is a content hash of normalized records/configuration.
Experiments are stored under `data/experiments`.

The serving API's `manifest_version` is a verified snapshot hash over the actual JSONL bytes, actual
image content hashes, preparation version and split policy. `prepared_manifest_version` separately
exposes `manifest.json.version` so a preparation manifest can be traced to its runtime verification.
Image contents are verified again against the run snapshot before inference; replacing an image or
editing split policy invalidates selections even when the JSONL is unchanged.

## Offline analysis sidecars (not served)

`python -m puma.rescore` writes, per frozen run, to `data/analysis/rescoring/`: `<run_id>.jsonl`
(recomputed v3 fields per prediction row plus joined `question`, `judge_label`, `judge_reason`,
`judge_model`; frozen prediction files are never modified), `<run_id>.summary.json` (per
strategy/annotation-type slice: `low_f1_rows`, `low_f1_abstained`, `low_f1_judged`,
`low_f1_scoring_artifacts`, `artifact_share_of_low_f1`, `low_f1_semantic_misses`), and with `--blind`
`<run_id>.blind.csv` (utf-8-sig, reviewer-facing; model answer and reference shuffled per row by a
SHA-256 seed of record_id+strategy) plus `<run_id>.blind_key.json` (de-anonymisation key, mode 0600,
never distributed with the CSV). `python -m puma_data measure-hc18` writes
`data/analysis/hc18-measurement/per_image.jsonl` and `report.json`. Sidecars are derived analysis
products: deleting them is safe, regenerating is deterministic except for judge/blind-shuffle
randomness.

The serving layer never reads `data/analysis`; it is excluded from `manifest_version` snapshots and
from experiment locking.
