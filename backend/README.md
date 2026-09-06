# PUMA business API

Spring Boot 4.1.1, Java 21+, Maven 3.9+. React calls this service; this service sends images to the internal Python service. Provider API keys belong only in Python's environment.

```sh
cd backend
mvn test
mvn package
java -jar target/puma-backend-0.1.0.jar
```

Set environment variables in your shell or orchestration tool before launch. Spring does not automatically load repository `.env` files.

| Variable | Default | Purpose |
| --- | --- | --- |
| `PUMA_BACKEND_HOST` | `127.0.0.1` | Listener address; container defaults to `0.0.0.0` |
| `PUMA_BACKEND_PORT` | `8080` | HTTP port |
| `PUMA_PIPELINE_URL` | `http://127.0.0.1:8000` | Internal Python service, no `/v1` suffix |
| `PUMA_PIPELINE_TIMEOUT_SECONDS` | `600` | Pipeline response timeout; use a value greater than the Python total answer timeout, at most 3600 |
| `PUMA_DB_URL` | `jdbc:h2:file:./storage/puma;DB_CLOSE_ON_EXIT=FALSE` | Persistent H2 by default; PostgreSQL accepts `jdbc:postgresql://host:5432/puma` |
| `PUMA_DB_USERNAME` | `sa` | Database user |
| `PUMA_DB_PASSWORD` | empty | Database password |

The connection timeout is 5 seconds; redirects are disabled. The API binds locally by default. For external use, place it behind authentication, TLS, and request limits. No permissive CORS policy is enabled: use Vite's `/api` development proxy or a same-origin reverse proxy.

`POST /api/questions` accepts multipart `image` (PNG/JPEG/WebP, 10 MiB maximum), `question` (1–2000 characters), and optional `strategy` (`direct_vqa`, `rag_vqa`, `staged_agent`; default `staged_agent`). MIME and signature are checked before forwarding; the Python service performs full image decoding. Total multipart request size is limited to 11 MiB. Only successful responses are stored, with an opaque ID, sanitized image filename, question, and UTC timestamp. Image bytes are not stored by this service. `GET /api/questions` returns the most recent 50 records.

Dataset and experiment routes follow [the API contract](../docs/api-contract.md). Image previews accept only a `record_id`, never a client filesystem path, and responses are capped at 10 MiB. The Python service owns record lookup and containment checks. Experiment JSON bodies are capped at 64 KiB, including chunked requests. Upstream HTTP failures retain their status and a bounded safe `{detail}` message; network/timeout failures return 504 and malformed upstream data returns 502. A failed provider call never creates a history record.

The default H2 database resides in `backend/storage` when started from this directory. Mount `/app/storage` for Docker persistence. Hibernate updates this prototype schema automatically; introduce versioned migrations before production deployment. Actuator exposes only `/actuator/health` without details. The public `/api/health` reports `degraded` when Python is unreachable and never returns provider keys.
