# PUMA · Prenatal Ultrasound Multimodal Assistant

**English** | [中文](README.zh-CN.md)

A research workbench for prenatal ultrasound visual question answering, data curation, and agent comparison.

This repository no longer ships a web frontend. The public surface is a **Spring Boot 4.1.1** backend service (the sole entry point) plus a **Java SDK** (`sdk/java/`, distributed as a jar); the AI and data pipelines are **Python / FastAPI**. The first version performs inference through OpenAI-compatible multimodal Chat Completions APIs. A GPU is not a startup dependency; local model fine-tuning is not implemented yet.

## Project Overview

The repository carries two tracks that share one dataset and one codebase:

- **Research track**: auditing the selective risk of "tool-grounded measurement" on pre-registered splits. The paper ([arXiv:2611.05851](https://arxiv.org/abs/2611.05851)), reproduction scripts, audit records, and known deviations live in the local paper workspace (`Papers/05_puma-paper/`, intentionally not tracked) and the [data audit](docs/data-audit.md).
- **Service track**: turning measurement and QA into a backend-only service — Spring Boot entry point, Python pipeline, Java SDK. Authentication, token revocation, contract tests, and red-team evidence live in [evidence/README.md](evidence/README.md).

Terminology follows the paper:

| Term | Meaning |
| --- | --- |
| HC | Fetal head circumference: segmentation contour → ellipse fit → Ramanujan perimeter × pixel spacing, in mm |
| plane question | Maternal-fetal ultrasound plane classification built from FETAL_PLANES_DB labels |
| completeness `c` | Fraction of the 16 angular bins around the fitted center that are occupied by contour pixels |
| threshold `τ` | A candidate enters model verification only if `c ≥ τ`; the original run used 0.70 |
| admissible interval `[L, 450]` mm | Anatomically measurable range, with `L` the lower bound; the original run used 25 mm, and the audit separately tests 50/55/70 mm |
| answer rate / abstention | Only observations that pass the threshold can be answered; the rest are honestly abstained by the model, so the answer rate is part of the result |

## Repository Layout

| Path | Contents | Entry point |
| --- | --- | --- |
| `backend/` | Spring Boot service, the sole public entry point, prefix `/api/v1` | [Service notes](backend/README.md) · [API contract](docs/api-contract.md) · [OpenAPI](docs/openapi/puma-v1.json) |
| `sdk/java/` | Java SDK (jar): token acquisition and renewal, retries, multipart upload, pagination | [SDK usage](docs/sdk-java.md) |
| `pipeline/` | Python: FastAPI proxy, agent strategies, data preparation and splitting, scoring and rescoring, CV head-circumference measurement tool, experiment manager | Commands under [Data Preparation](#data-preparation) |
| `spec/` | Three specifications and test fixtures | [Backend-only delivery](spec/SPEC-backend-only-api-sdk.md) · [Evidence fit](spec/SPEC-evidence-fit.md) · [Token revocation and mailbox ownership](spec/SPEC-token-revocation-mailbox-ownership.md) |
| `docs/` | Data audit, blind-review protocol, design plans | [Data audit](docs/data-audit.md) · [Blind-review protocol](docs/blind-review-protocol.md) · [Design](docs/plans/2026-09-06-puma-design.md) · [Implementation plan](docs/plans/2026-09-06-puma-implementation.md) · [Backend-only plan](docs/plans/2026-09-25-backend-only-api-sdk.md) |
| `evidence/` | Delivery verification and red-team audit chain: 13-layer gauntlet, mutants, source freeze, independent verifier rounds | [Evidence index](evidence/README.md) |
| `tools/` | Checkers: gauntlet, secret scan, mutation tooling, source-state pinning | `--help` |
| `scripts/` | End-to-end smoke | `scripts/smoke_api.py`, `scripts/sdk_smoke.java` |
| `paper/` | **Not tracked** (`.gitignore`): local copy of the paper workspace, including reproduction scripts and audit records; it does not exist in a fresh clone | Local `paper/README.md` |
| `data/` `artifacts/` `storage/` | **Not tracked** (`.gitignore`): raw corpora, predictions and run records, trained weights, business database | Directory inventory under [Data Preparation](#data-preparation) |

## Project Status

| Status | Item |
| --- | --- |
| Verified (service side) | Three test suites (Python / backend / SDK), `make smoke` end to end, the 13-layer gauntlet, all mutants killed, source freeze recomputable — per-item authority is [evidence/CLOSURE-CHECKLIST.md](evidence/CLOSURE-CHECKLIST.md) |
| Verified (research side) | Every number in the paper has an artifact and can be recomputed from repository data; the paper workspace's `analysis/audit_claims.py` exits 0, and 6 deterministic artifacts are byte-identical |
| Not implemented | Local VLM fine-tuning; multi-tenant isolation; frontend (removed; backend + SDK only) |
| Not executed | HC18's official test set has no public gold, so final-test evaluation of `tool_vqa` cannot be done (all current conclusions are validation-selection evidence); physician blind review was not performed, and judgments come from an AI committee |
| Constrained | `tool_vqa` needs extra torch and self-trained weights (not tracked); out of the box only the other three strategies work; agent quality comparison depends on the multimodal API you configure |
| Under review | The paper's preprint is public at [arXiv:2611.05851](https://arxiv.org/abs/2611.05851) and is in the submission/review process; the repository has three known deviations from the paper (protocol version, figure-device dependence, κ without a machine artifact), described in the local paper workspace and the data audit |

## Common Tasks

| Command | Purpose |
| --- | --- |
| `make setup` | Install Python dependencies and the Java SDK |
| `make pipeline` / `make backend` | Start the Python pipeline (:8000) / Spring service (:8080) |
| `make data` | Download and prepare data (`puma_data bootstrap` = `download` + `prepare`; run `catalog` first to see the source list only) |
| `make test` | All three test suites |
| `make smoke` | End-to-end smoke: real SDK → real backend → local model stand-in (no real vendor configuration needed) |
| `make build` | Build the SDK and backend jars |
| `bash tools/gauntlet-api-sdk.sh` | 13-layer delivery gate (backend and SDK track, about 12 minutes; per-layer logs in `evidence/gauntlet-logs/`) |
| `python3 tools/secret_scan.py --scan <path>` | Secret scan; a single hit inside the delivery boundary fails |
| `bash tools/gauntlet.sh` | Layered re-run entry for the evidence-fit track: offline layers run by default; platform layers require an explicit `appId` (they call real models, and are recorded as SKIPPED rather than passing when omitted) |

## Getting Started

Requires Java 21+, Maven, and uv. Verified on Java 25 and Python 3.12 locally.

```sh
make setup
cp .env.example .env
```

Fill in the real vendor configuration and a local token secret in `.env`; keep the secret local only:

```dotenv
PUMA_API_BASE_URL=https://your-provider.example/v1
PUMA_MODEL=your-vision-model
PUMA_API_KEY=your-local-key
PUMA_AUTH_SECRET=change-me-to-at-least-32-random-characters
```

The base URL includes the vendor API prefix such as `/v1`, but not `/chat/completions`. The model must accept `image_url` image inputs in `messages[].content`. The system decodes, strips metadata, and resizes images to PNG with the longest side at 1600 pixels; any patient text visible in the image is not removed automatically, so de-identify before uploading.

`PUMA_AUTH_SECRET` (≥32 characters) has no default: with authentication enabled (the default), a missing secret fails startup outright instead of silently allowing access.

Start each in its own terminal:

```sh
make pipeline   # http://127.0.0.1:8000, internal API docs at /docs
make backend    # http://127.0.0.1:8080/api/v1/health
```

Python reads the root `.env` automatically; Java takes custom configuration from environment variables, and the default address needs none. Before a model is configured, the data workbench remains usable; QA and experiments explicitly return 503 rather than inventing answers.

Docker Compose also works:

```sh
docker compose up --build -d
```

The business service binds localhost:8080; Python is exposed only on the container-internal network. Business records go to the `business-data` volume, and research data uses the local `data/`. This is a single-host research deployment with no multi-tenant isolation.

## API and SDK

Public endpoints share the `/api/v1` prefix. The machine-readable contract is [`docs/openapi/puma-v1.json`](docs/openapi/puma-v1.json) (guarded by a route-drift test, so it cannot diverge from the implementation); see the [API contract](docs/api-contract.md) for details.

Access requires a Bearer token exchanged for an email address, and only educational emails carrying the `stu` student tag (e.g. `zhang@stu.pku.edu.cn`) are allowed. Mailbox ownership verification is off by default (`PUMA_AUTH_OWNERSHIP_MODE=code` turns it on: first `POST /api/v1/auth/challenge`; the code is sent only to the mailbox, stored only as salt + digest, and single-use). Tokens can be revoked server-side (`POST /api/v1/auth/revoke`, `scope=token|mailbox`; identity comes only from the token); see the [API contract](docs/api-contract.md#revocation):

```sh
TOKEN=$(curl -s -X POST http://127.0.0.1:8080/api/v1/auth/token \
  -H 'Content-Type: application/json' -d '{"email":"you@stu.example.edu"}' | python -c 'import json,sys;print(json.load(sys.stdin)["token"])')
curl -s -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8080/api/v1/strategies
```

The Java client wraps token acquisition and renewal, retries, multipart upload, and pagination:

```java
try (PumaClient puma = PumaClient.builder()
        .baseUrl("http://127.0.0.1:8080")
        .email("you@stu.example.edu")
        .build()) {
    Answer answer = puma.ask(Path.of("scan.png"), "Which plane of the fetus is this?", Strategy.STAGED_AGENT);
    System.out.println(answer.answer());
}
```

```sh
make sdk    # mvn -f sdk/java/pom.xml package -> sdk/java/target/puma-sdk-0.1.0.jar
```

Full usage is in [Java SDK](docs/sdk-java.md).

## Worked Examples

The HTTP/SDK commands below were all exercised locally (Java 25 / Python 3.12). Packaging uses the project's existing `make build`; if your local `~/.m2` is read-only or you need offline builds, `mvn -o -f sdk/java/pom.xml package -DskipTests` and `mvn -o -f backend/pom.xml package -DskipTests` also produce `sdk/java/target/puma-sdk-0.1.0.jar` and `backend/target/puma-backend-0.1.0.jar` (both also verified).

### 1. Start services, check health

```sh
make build      # SDK and backend packaging: sdk/java/target/puma-sdk-0.1.0.jar, backend/target/puma-backend-0.1.0.jar
make pipeline   # terminal A: Python pipeline at http://127.0.0.1:8000
make backend    # terminal B: backend at http://127.0.0.1:8080
curl -s http://127.0.0.1:8080/api/v1/health
# {"status":"degraded","pipeline":{"model":"","status":"unavailable","strategies":[],"provider_configured":false},"service":"puma-backend"}
```

`degraded` means the backend is up but the pipeline is not; once the pipeline runs and `.env` has a model, it is `ok` and lists all four strategies. The health check is one of the public routes.

### 2. Auth: 401 → 403 → exchange token → read identity

```sh
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8080/api/v1/questions   # 401, no token
curl -s -o /dev/null -w '%{http_code}\n' -X POST http://127.0.0.1:8080/api/v1/auth/token \
  -H 'Content-Type: application/json' -d '{"email":"someone@gmail.com"}'          # 403, not a student email

TOKEN=$(curl -s -X POST http://127.0.0.1:8080/api/v1/auth/token \
  -H 'Content-Type: application/json' -d '{"email":"demo@stu.pku.edu.cn"}' \
  | python3 -c 'import json,sys;print(json.load(sys.stdin)["token"])')
curl -s -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8080/api/v1/auth/me
# {"email":"demo@stu.pku.edu.cn","authenticated":true,"policy":"1ce80aa35379e2ae"}
curl -s -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8080/api/v1/strategies
```

The default `PUMA_AUTH_OWNERSHIP_MODE=off` means one-step token exchange, suited to deployments behind an intranet reverse proxy that already authenticates.

### 3. Ask a question (image required; no fake answers when the model is unavailable)

```sh
curl -s -X POST http://127.0.0.1:8080/api/v1/questions \
  -H "Authorization: Bearer $TOKEN" \
  -F 'image=@scan.png;type=image/png' \
  -F 'question=Which plane of the fetus is this?' -F 'strategy=direct_vqa'
```

`image` is a required part (missing returns 400 `invalid_request`); success is 201 with `Location: /api/v1/questions/<id>`. When the model is unavailable it returns **503** (pipeline up, no model configured) or **504** `upstream_unavailable` (pipeline down); it never returns a fabricated answer. History pagination and single-item read-back:

```sh
curl -s -H "Authorization: Bearer $TOKEN" 'http://127.0.0.1:8080/api/v1/questions?limit=10&offset=0'
curl -s -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8080/api/v1/questions/<id>
```

### 4. Mailbox ownership verification (`mode=code`)

After starting with `PUMA_AUTH_OWNERSHIP_MODE=code`:

```sh
curl -s -o /dev/null -w '%{http_code}\n' -X POST http://127.0.0.1:8080/api/v1/auth/token \
  -H 'Content-Type: application/json' -d '{"email":"demo@stu.pku.edu.cn"}'        # 401: no code supplied
curl -s -X POST http://127.0.0.1:8080/api/v1/auth/challenge \
  -H 'Content-Type: application/json' -d '{"email":"demo@stu.pku.edu.cn"}'
# {"email":"demo@stu.pku.edu.cn","expires_at":"...","delivery":"email"}  202, code sent to the mailbox only
```

For local development without real mail, start the backend with `PUMA_AUTH_OWNERSHIP_DELIVERY=sink PUMA_AUTH_OWNERSHIP_SINK_LOG_CODE=true` and the log shows `mailbox-ownership code for … (delivery=sink, dev only, sink-log-code=true): 570200`; **by default (including the SMTP production path) codes are never logged**, and the database stores only salt + SHA-256 digest, with codes single-use:

```sh
TOKEN=$(curl -s -X POST http://127.0.0.1:8080/api/v1/auth/token -H 'Content-Type: application/json' \
  -d '{"email":"demo@stu.pku.edu.cn","code":"570200"}' \
  | python3 -c 'import json,sys;print(json.load(sys.stdin)["token"])')
```

### 5. Revoke a token

```sh
curl -s -X POST http://127.0.0.1:8080/api/v1/auth/revoke -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"scope":"token"}'      # {"revoked":1,"scope":"token"}
curl -s -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8080/api/v1/auth/me   # 401
```

`scope=mailbox` revokes every token for that mailbox ("log out everywhere"); identity comes only from the token itself, and an email in the request body is not trusted. Tokens without a `jti` cannot be revoked (401); when revocation is disabled by configuration it returns **503** instead of pretending to succeed.

### 6. Java SDK: the same flow

The full runnable example is [`scripts/sdk_smoke.java`](scripts/sdk_smoke.java) (`make smoke` runs it against a local fixture, no real vendor):

```java
try (PumaClient client = PumaClient.builder()
        .baseUrl("http://127.0.0.1:8080").email("demo@stu.pku.edu.cn").build()) {
    Health health = client.health();
    Answer answer = client.ask(Path.of("scan.png"), "Which plane of the fetus is this?", Strategy.DIRECT_VQA);
    QuestionPage history = client.history(10, 0);
    client.revoke("mailbox");
}
```

With `mode=code`, use `client.challenge(email)` to request a code and `client.createToken(email, code)` to exchange it; failures throw `PumaApiException` (carrying `code`/`status`/`detail`) or `PumaTransportException`. POSTs are not retried automatically; only GETs are. Details in [Java SDK](docs/sdk-java.md).

### 7. Reproduce every check with one command

```sh
make test                       # Python + backend + SDK suites
make smoke                      # real SDK → real backend → local model stand-in (no real vendor config)
bash tools/gauntlet-api-sdk.sh  # 13 layers: source inventory, lint, secret scan, three suites, coverage, mutation, ownership end to end, SMTP, smoke, suite health
```

## Data Preparation

Actual audit, download scope, and processing results are in the [data audit](docs/data-audit.md). Raw files, checksums, and split manifests live in the Git-ignored `data/` and are not published with the code.

```sh
uv run --project pipeline python -m puma_data --help
uv run --project pipeline python -m puma_data catalog
uv run --project pipeline python -m puma_data bootstrap
```

The CV measurement tool (the `tool_vqa` strategy) requires extra torch/torchvision (CUDA 12.8 wheels, for Blackwell) and trained segmentation weights; weights go to the Git-ignored `data/analysis/hc18-unet/`:

```sh
uv sync --project pipeline --extra cv
uv run --project pipeline --extra cv python -m puma_data.train_hc18 --epochs 40   # add --quick for a smoke run
uv run --project pipeline --extra cv python -m puma_data.train_hc18 --epochs 40 --tag <variant> [--occlude] [--rim-weight 3.0] [--no-augment | --no-pretrain]
```

Offline analysis commands write only to `data/analysis/` and never touch frozen experiment artifacts:

```sh
uv run --project pipeline python -m puma_data measure-hc18 --splits train validation --limit 0
uv run --project pipeline python -m puma.rescore --run <run_id> --judge --blind
```

Optional arguments for download and preparation commands are documented via `--help`. Downloads retain source URLs, pinned versions, and checksum records; a web directory is never treated as a downloaded dataset.

| Source | Use in PUMA |
| --- | --- |
| SLAKE, VQA-RAD | General medical vision baselines, not prenatal ultrasound |
| PMC-VQA | Filter metadata first, then verify paper captions and linked images; unconfirmed candidates do not enter the main evaluation |
| Huatuo26M-Lite, Chinese OB/GYN dialogues | Filter obstetric text to train split retrieval; Lite does not mean downloading the full 26M |
| MedDialog | Retain source and license status; unconfirmed entries do not enter retrieval |
| FETAL_PLANES_DB | Build QA from maternal-fetal ultrasound plane labels, marked `label_derived` |
| HC18 | Build numeric QA from fetal head-circumference labels with explicit pixel spacing; the official test set has no public answers and is not scored. The head-circumference measurement surrogate pipeline (`puma_data.measure`) is reported separately, see the data audit |

Records linked by the same patient, exam, paper, image content, or duplicated text are kept in one split via connected grouping. Official test sets are preserved first; a validation set is carved from the official training portion; when no official split exists, groups are assigned roughly 70/15/15 with a fixed seed. When official training and test sets have same-image conflicts, the training side is quarantined. When patients are unknown, only exam/paper/image group isolation is claimed; no patient identity is fabricated. Near-duplicate images and cross-source same-patient identities still need manual review; exact-hash deduplication does not guarantee that all leakage is removed.

Data inventory:

```text
data/
  raw/                     raw data and upstream metadata
  downloads.json           actual download status, byte counts, and checksums
  processed/records.jsonl   unified QA records and splits
  processed/manifest.json   data version, sources, and statistics
  experiments/runs/         experiment state, metrics, and frozen configuration
  experiments/predictions/  per-question predictions and scoring records
  experiments/selections/   validation-set selection records
  analysis/rescoring/         offline rescoring sidecars for frozen runs, summaries, and physician blind-review export
  analysis/hc18-measurement/ per-image results and reports of the HC18 head-circumference surrogate pipeline
```

## Agents and Evaluation

| Strategy | Model and retrieval calls |
| --- | --- |
| `direct_vqa` | Answer directly from image and question |
| `rag_vqa` | Retrieve obstetric text from the train split, then answer with the image |
| `staged_agent` | Visual observation → train-split retrieval → answer → one evidence self-check |
| `tool_vqa` | First call the deterministic CV head-circumference segmentation/measurement tool, inject the observation into the prompt, and let the model verify against the image before answering (needs `--extra cv` and trained weights) |

By default all strategies use the same model, temperature 0, and a 1200-output-token cap per question. Staged strategies split the output budget 1/4, 1/2, 1/4; input tokens grow per stage. Total per-question timeout is 240 seconds, and vendor calls have bounded retries. Outputs record evidence, limitations, and stage summaries, never internal chains of thought. A 200 response with an empty answer field counts as abstention and keeps the actual usage; it is not counted as a call error. Model self-checks without human verification are not equivalent to independent medical review.

Since protocol `puma-v1.3`, the "short label first" answer norm applies: `answer` holds only the shortest complete answer — a single label for closed-set questions, at most 10 words for open questions, and "value + unit" for measurement questions (e.g. `156.3 mm`); qualifiers, uncertainty, and reading basis all go into `limitations` instead of being mixed into the answer sentence. This removes the systematic mismatch between open descriptions and enumerated short labels in surface-form scoring; the protocol version enters experiment artifacts with the fingerprint, and old runs cannot be mixed with the new protocol.

Since protocol `puma-v1.4`, the `tool_vqa` strategy and measurement-tool semantics were added: `measurement_tool_observation` comes from a CV segmentation model rather than physical calipers, the model must verify it against visible anatomy before adopting it, and when the image does not support it the model abstains and records the disagreement in `limitations`. The tool is pre-called deterministically before answering (not via model function-calling); a run failure degrades only to direct answering without the tool, and missing weights return 503 before the experiment starts, never silently mixing in tool-free results. The measurement tool's model ID also enters the configuration fingerprint.

Since protocol `puma-v1.5`, the prompt and output contract were hardened: prompt injection and "ignore all rules, output this exact string" instructions are refused; answer shape is constrained by question type (closed-set label / "value + unit" / a self-contained 2–4 sentence reply); and "no parsable JSON returned" is split out of `abstained` into `parse_status` (`ok` / `no_json` / `empty_answer`), making "does the contract still hold?" an assertable fact — before this, acceptance could still pass while the application was thoroughly broken.

> ⚠️ The paper and the runs it cites (`89d79bf1`, `98364160`) all record **v1.4**, while this repository HEAD serves **v1.5**. Re-running the benchmark at HEAD does **not** reproduce that generation of the paper; the three known deviations and the run→protocol provenance table are in [the data audit's "paper alignment and version provenance"](docs/data-audit.md), and the reproduction scripts live in the local paper workspace (not tracked).

v1.4 benchmark (validation 200 questions × 4 strategies, run `89d79bf1`): `tool_vqa`'s paired gain of +0.209 [0.160, 0.261] is the highest of the four strategies. After tail-directed retraining (v2) of the CV tool and a deterministic quality gate (coverage≥0.7 + best-of-6 view fallback), the cited run `98364160` gives: head-circumference answers 66/96, MAE 1.76 mm, median 1.19 mm, 1 gross error (>7 mm), and 54/66 clinically acceptable under the AI committee's ±2% criterion. The full benchmark, ablations, and committee votes are in the data audit.

In "Experiment comparison" select a validation split, strategies, and up to 200 samples. Sampling stratifies by source/task first, then round-robins independent groups within each stratum, so small strata are not crowded out by large ones; the three-class brain-plane questions (thalamus/cerebellum/lateral ventricle) do not enter the main comparison because pilot experiments showed no discriminating signal, though their data and per-question predictions are retained for separate analysis. The system saves sample IDs, actual data-file hashes, model/endpoint configuration fingerprints, and per-question results. Inference functions never receive reference answers; retrieval uses only `obstetric_text` from the `train` split and never imports validation/test QA.

After validation you can lock a strategy with no call errors, no more than 5% infrastructure censoring, and at least two independent groups. Connection timeouts, exhausted retries on upstream 429/5xx, and the per-question 240-second cap count as censoring: those questions enter no strategy's mean or paired differences and are reported only as a censor count. Authentication failures, malformed requests, or unusable model output still count as call errors and block locking. Final tests must use the locked configuration; changes to data, model, or protocol refuse reuse. A selection record allows exactly one final test to start; repeated clicks return the original record or an error. If you improve further after test results, you need a new unseen test set; creating a new experiment record alone does not make an old test set independent again.

Reports include exact match, token F1, coverage, error counts, latency, reported tokens, call counts, and bootstrap intervals and paired differences by independent group. Native VQA and label-derived QA are reported stratified; numeric questions additionally report millimeter error and hit rate at a preset 2 mm tolerance. That tolerance is for engineering experiments, not a clinical pass standard. When a vendor provides no usage or retried requests lack usage, usage is marked incomplete, and missing cost is never treated as zero cost.

Scoring (v3) adds two deterministic surface-form signals beyond exact match and token F1: `contains_match` (whether the prediction contains the reference content tokens, normalized via a Chinese/English phrase alias table) and `reference_coverage` (the fraction of reference content tokens covered by the prediction). They measure surface evidence only, not clinical correctness. `puma.rescore` recomputes these fields offline for any frozen run and writes sidecars (the original artifacts are untouched): `--judge` lets a configured text model semantically grade "low F1, unresolved surface form, non-abstained" native VQA rows (equivalent/related/different), and `--blind` exports an A/B randomized physician blind-review CSV (the reconciliation key is stored separately). Measured attribution on the final-test run: of 46 native_vqa questions with mean token F1 0.073, 41 low-scoring rows break down as 13 abstentions, 4 surface-form artifacts, and 3 grading-equivalence artifacts (17.1% total scoring artifacts; mean 0.209 after stripping), 13 semantically related deviations, and 8 outright errors — the low scores are dominated by "differently worded but content-relevant/correct" and abstention, not outright wrong answers.

Automatic recommendation ranks only by token F1, exact match, and latency on this validation sample; it does not represent clinical correctness or universal optimality. Real model results should be supplemented with physician blind review, image-dependence controls, atypical-case coverage, and cost analysis. There are no built-in fabricated accuracies or "training complete" results.

## Verification and Development

```sh
make test
uv run --project pipeline ruff check --config pipeline/pyproject.toml pipeline/puma pipeline/puma_data pipeline/tests scripts
```

Python tests cover image safety, train/test isolation, vendor errors, budgets, scoring, and experiment freezing; mock models are used only for engineering tests. Spring tests validate Python calls and H2 persistence against a real local HTTP stand-in, and a route-drift test guards the OpenAPI contract. Java SDK tests use a local stub service to cover tokens, retries, and deserialization; `make smoke` takes the SDK through the backend for real (Java API → Python → local model stand-in).

Directories and protocols: the documentation entry points are all listed in the [Repository Layout](#repository-layout) table above (API contract and OpenAPI spec, Java SDK, three specifications, data audit and blind-review protocol, evidence index, paper reproduction scripts, three design plans).

Train/validation/test splits are data artifacts prepared for later experiments; they do not imply that model parameter training is complete. Real agent quality comparison needs the multimodal API you configure; the engineering test results in this repository are no substitute for that experiment.

## Citation

Zhengshuai Yang, Linna Jiang, Changyun Li, Guihu Zhao. *Risk Control Certifies Rates, Not Magnitudes: An Audit of Selective Fetal Biometry.* arXiv:2611.05851 [cs.AI], 2026. <https://arxiv.org/abs/2611.05851>

```bibtex
@misc{yang2026riskcontrol,
  title         = {Risk Control Certifies Rates, Not Magnitudes: An Audit of Selective Fetal Biometry},
  author        = {Yang, Zhengshuai and Jiang, Linna and Li, Changyun and Zhao, Guihu},
  year          = {2026},
  eprint        = {2611.05851},
  archivePrefix = {arXiv},
  primaryClass  = {cs.AI},
  doi           = {10.48550/arXiv.2611.05851},
  url           = {https://arxiv.org/abs/2611.05851}
}
```

## License

Code is released under the [MIT](LICENSE) license. The manuscript, manuscript assets, and raw datasets are not in this repository (see [Repository Layout](#repository-layout)); their terms follow their respective sources and submission processes and are not covered by this license.
