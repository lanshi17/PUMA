# PUMA business API

Spring Boot 4.1.1, Java 21+, Maven 3.9+. This service is the only public entry point: clients call it
through the [Java SDK](../docs/sdk-java.md) (or plain HTTP), and it forwards images to the internal
Python service. Provider API keys belong only in Python's environment.

```sh
cd backend
mvn test
mvn package
java -jar target/puma-backend-0.1.0.jar
```

Set environment variables in your shell or orchestration tool before launch. Spring does not
automatically load repository `.env` files.

| Variable | Default | Purpose |
| --- | --- | --- |
| `PUMA_BACKEND_HOST` | `127.0.0.1` | Listener address; container defaults to `0.0.0.0` |
| `PUMA_BACKEND_PORT` | `8080` | HTTP port |
| `PUMA_PIPELINE_URL` | `http://127.0.0.1:8000` | Internal Python service, no `/v1` suffix |
| `PUMA_PIPELINE_TIMEOUT_SECONDS` | `600` | Pipeline response timeout; use a value greater than the Python total answer timeout, at most 3600 |
| `PUMA_DB_URL` | `jdbc:h2:file:./storage/puma;DB_CLOSE_ON_EXIT=FALSE` | Persistent H2 by default; PostgreSQL accepts `jdbc:postgresql://host:5432/puma` |
| `PUMA_DB_USERNAME` | `sa` | Database user |
| `PUMA_DB_PASSWORD` | empty | Database password |
| `PUMA_AUTH_REQUIRED` | `true` | Reject unauthenticated calls to business routes |
| `PUMA_AUTH_SECRET` | none | HS256 signing secret, at least 32 characters; required when auth is on, and startup fails without it |
| `PUMA_AUTH_TOKEN_TTL_DAYS` | 30 | Token lifetime, 1–365 days |
| `PUMA_AUTH_REQUIRE_EDU_DOMAIN` | `true` | Require an `edu`/`ac` label in the mailbox domain |
| `PUMA_AUTH_STUDENT_LABEL_PREFIXES` | `stu,student` | Labels that mark a student subdomain |
| `PUMA_AUTH_ALLOWED_EMAIL_DOMAINS` | empty | Optional CSV allowlist that replaces the generic rule |
| `PUMA_AUTH_REVOCATION_ENABLED` | `true` | Keep an issuance ledger and honour `POST /api/v1/auth/revoke`; when `false` that endpoint answers `503` instead of pretending |
| `PUMA_AUTH_OWNERSHIP_MODE` | `off` | `off` keeps the single-step token flow; `code` requires a one-time mailbox code. Closed set: any other value (including empty) refuses startup rather than silently falling back to `off` |
| `PUMA_AUTH_OWNERSHIP_DELIVERY` | `sink` | `sink` keeps codes in memory (dev); `smtp` really sends them |
| `PUMA_AUTH_OWNERSHIP_SINK_LOG_CODE` | `false` | Dev only: write the plaintext code to the log. Left off because codes must not reach logs |
| `PUMA_AUTH_OWNERSHIP_SMTP_TRUST_STORE` | empty | Optional `PKCS12`/`JKS` trust store to pin the relay's private CA instead of the JVM default |

The connection timeout is 5 seconds; redirects are disabled. The API binds locally by default. For
external use, place it behind TLS and request limits.

## Authentication

`POST /api/v1/auth/token` with `{"email": "..."}` returns a Bearer token; send it as
`Authorization: Bearer <token>`. Only student mailboxes pass: an `edu`/`ac` domain label plus a
student label outside the registrable domain (or an explicit allowlist entry). A malformed address is
`400`, an ineligible one is `403 ineligible_email`. Tokens are HS256 JWTs carrying a policy
fingerprint and a `jti`; changing the eligibility rule invalidates existing tokens.

Two things a token is *not* by itself:

* **Revocable without the ledger.** `POST /api/v1/auth/revoke` with `{"scope": "token"}` kills the
  presented token and `{"scope": "mailbox"}` kills every live token of that mailbox. Identity always
  comes from the token, never from the body. With `PUMA_AUTH_REVOCATION_ENABLED=false` the endpoint
  answers `503` rather than pretending to revoke.
* **Proof of mailbox ownership.** With `PUMA_AUTH_OWNERSHIP_MODE=code`, ask for a one-time code with
  `POST /api/v1/auth/challenge` and send it as `{"email": ..., "code": ...}` to `/auth/token`. Codes
  are stored as a salted SHA-256 digest, are single-use, expire, and are charged against a per-mailbox
  attempt budget. SSO/OIDC is still unimplemented, so a token is no stronger than the mailbox flow
  behind it.

Two configuration combinations are allowed but called out with a startup WARNING: `delivery=smtp`
with `smtp-start-tls=false` (the SMTP password and the code travel in cleartext — nothing in the
client can fix that, enable STARTTLS) and `mode=code` with `delivery=sink` (codes never leave the
process). The default development combination (`mode=off`, `delivery=sink`) stays quiet.

Public routes are exactly `GET /api/v1/health`, `POST /api/v1/auth/token`, `GET /api/v1/auth/policy`
and `POST /api/v1/auth/challenge`. With `PUMA_AUTH_REQUIRED=false` anonymous callers may use the rest
and their history is attributed to `anonymous@local`; a present-but-invalid token is still rejected,
and `/auth/revoke` still demands an identity.

## Routes

Everything lives under `/api/v1` and every error is `{detail, code, status}` with a stable `code`. See
[the API contract](../docs/api-contract.md) and [`docs/openapi/puma-v1.json`](../docs/openapi/puma-v1.json)
for the full surface; a test fails the build if the routes, the anonymous path list or the error-code
enum drift from the documented contract.

`POST /api/v1/questions` accepts multipart `image` (PNG/JPEG/WebP, 10 MiB maximum), `question`
(1–2000 characters), and optional `strategy` (`direct_vqa`, `rag_vqa`, `staged_agent`, `tool_vqa`;
default `staged_agent`). MIME and signature are checked before forwarding; the Python service performs
full image decoding. Total multipart request size is limited to 11 MiB. Only successful responses are
stored, with an opaque ID, sanitized image filename, question, and UTC timestamp; success is
`201` with a `Location` header. Image bytes are not stored by this service. History is per mailbox:
`GET /api/v1/questions?limit=&offset=` returns `{items,total,limit,offset}`, foreign ids answer `404`.

Dataset and experiment routes proxy Python, including the paged record listing and the image endpoint
that accepts only a `record_id`. Responses are capped at 10 MiB, every JSON request body at 64 KiB, and
multipart uploads at 11 MiB; the byte count is enforced while reading, so chunked requests cannot slip
past it. Upstream HTTP failures retain their status and a bounded safe `{detail}` message;
network/timeout failures return 504 and malformed upstream data returns 502. A failed provider call
never creates a history record.

No permissive CORS policy is enabled, because the intended client is the SDK or a same-origin reverse
proxy rather than a browser page.

The default H2 database resides in `backend/storage` when started from this directory. Mount
`/app/storage` for Docker persistence. Hibernate updates this prototype schema automatically;
introduce versioned migrations before production deployment. Actuator exposes only
`/actuator/health` without details. `/api/v1/health` reports `degraded` when Python is unreachable and
never returns provider keys.
