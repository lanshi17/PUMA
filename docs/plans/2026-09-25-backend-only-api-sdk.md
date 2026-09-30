# PUMA Backend-Only + API/SDK Plan

**Status:** completed
**Created:** 2026-09-25
**Completed:** 2026-09-28

**Goal:** Drop the web entry point entirely. Keep PUMA as a backend service with a well-defined public
HTTP API, and ship a Java SDK so that callers never hand-roll the wire format, tokens or retries.

**Architecture:** Spring Boot stays the only public entry point and continues to call the Python
FastAPI logic internally. No browser client remains in the repository. Clients use the `org.puma:puma-sdk`
jar, which speaks `/api/v1` over the JDK HttpClient.

**Tech Stack:** Spring Boot 4.1.1, Java 21+, Jackson 3, H2/PostgreSQL, Maven 3.9+, Python 3.12,
FastAPI, httpx, pytest, JUnit 5, AssertJ.

---

### Task 1: Confirm scope and remove the frontend

Decided with the requester: Spring remains the entry point calling Python; the SDK is a jar; access is
by email and only for student (`stu`) education mailboxes; the frontend is deleted outright rather than
kept behind a flag. Deleted `frontend/` and `scripts/smoke_browser.py`, and removed every reference
from `Makefile`, `compose.yaml`, `.gitignore`, `.env.example` and the READMEs.

### Task 2: Version and freeze the public API

Moved the public prefix from `/api` to `/api/v1` so future breaking changes have somewhere to go, and
kept Python's internal prefix at `/v1` (never public). Introduced a single error envelope
`{detail, code, status}` with an `ApiErrorCode` enum, mapped upstream failures to `upstream_error` /
`upstream_unavailable`, and replaced the bare-array history response with a page object
`{items,total,limit,offset}`. Wrote `docs/openapi/puma-v1.json` by hand — a build-time route-drift test
(`ApiContractTest`) compares the documented METHOD+path set, the anonymous-path list and the error-code
enum against the running Spring mappings, which is stricter than a generated document nobody checks.
springdoc was rejected because the sandbox cannot resolve new Maven artifacts offline; the drift test
gives the same guarantee without the dependency.

### Task 3: Student-mailbox authentication

Added `puma.auth.*` configuration with fail-closed validation (`PUMA_AUTH_SECRET` ≥32 characters is
required when auth is on). `EmailPolicy` normalises and validates the mailbox, requires an `edu`/`ac`
domain label plus a student label outside the registrable domain, and honours an optional allowlist that
replaces the generic rule. `TokenService` issues stateless HS256 JWTs carrying a policy fingerprint so a
tightened rule invalidates old tokens. `AuthFilter` protects `/api/**` except health, token and policy;
it rejects a bad token even when auth is disabled. Every question record gained an `ownerEmail` with an
index, so history, reads and deletes are per-mailbox and foreign ids answer `404` rather than leaking
existence.

### Task 4: Java SDK

Built `sdk/java` (`org.puma:puma-sdk:0.1.0`, `Automatic-Module-Name: org.puma.sdk`) with one runtime
dependency, Jackson 3. `PumaClient` plus a builder covers health, strategies, auth, questions, datasets,
records, images, experiments and selection. `TokenManager` fetches and renews tokens lazily; the
transport retries idempotent requests on connection failure/429/5xx, retries POST only when the request
provably never arrived, honours a small `Retry-After`, re-authenticates once after a `401`, and maps the
error envelope onto `PumaApiException(status, code, detail)`. Ten tests run against a
`com.sun.net.httpserver` stub.

### Task 5: Verification

`mvn -f backend/pom.xml test` → 32 tests; `mvn -f sdk/java/pom.xml test` → 10 tests;
`pytest pipeline/tests` → 98 tests. `scripts/smoke_api.py` was rewritten for `/api/v1` and student
tokens and now also runs `scripts/sdk_smoke.java` against the live backend, so one command proves
Java API → Python → fixture end to end, including token issuance, `401`/`403`/`400` behaviour,
per-mailbox paging, paging of records, the image proxy, a three-strategy validation, the selection lock
and a final test run: 22 provider calls, `status: passed`.

### Task 6: Documentation

Rewrote `docs/api-contract.md` around `/api/v1`, errors, authentication and paging; added
`docs/sdk-java.md`; rewrote `README.md` and `backend/README.md` for a backend-only project. Historical
plans from 2026-09-06 still describe the React frontend on purpose — they record what was built then,
not what exists now.

**Known limits:** mailbox ownership is only checked by address shape (no SMTP/SSO proof), tokens cannot
be revoked individually, and there is no SDK for languages other than Java.
