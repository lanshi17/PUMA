# PUMA Java SDK

`org.puma:puma-sdk:0.1.0` is a small, dependency-light client for the public `/api/v1` contract. It
works the same whether you embed it in a JVM service or use it from a script; nothing here requires
Spring, and the only runtime dependency is `tools.jackson.core:jackson-databind` (Jackson 3) plus the
JDK's built-in `HttpClient`.

- Source: [`sdk/java/`](../sdk/java)
- Contract: [`docs/api-contract.md`](api-contract.md), [`docs/openapi/puma-v1.json`](openapi/puma-v1.json)
- Java 21+ (built and tested on JDK 25)

## Build and install

```sh
mvn -f sdk/java/pom.xml package     # -> sdk/java/target/puma-sdk-0.1.0.jar
mvn -f sdk/java/pom.xml install     # publish to the local repository for sibling projects
mvn -f sdk/java/pom.xml test        # unit tests against a local stub server
```

```xml
<dependency>
  <groupId>org.puma</groupId>
  <artifactId>puma-sdk</artifactId>
  <version>0.1.0</version>
</dependency>
```

The jar declares `Automatic-Module-Name: org.puma.sdk`.

## Quick start

```java
import java.nio.file.Path;
import org.puma.sdk.PumaClient;
import org.puma.sdk.Strategy;
import org.puma.sdk.model.Answer;

try (PumaClient puma = PumaClient.builder()
        .baseUrl("http://127.0.0.1:8080")          // backend root, no /api/v1 suffix
        .email("zhang@stu.pku.edu.cn")             // student mailbox: the SDK handles the token
        .build()) {

    Answer answer = puma.ask(Path.of("scan.png"), "这是胎儿的哪个切面？", Strategy.STAGED_AGENT);
    if (answer.didAbstain()) {
        System.out.println("Abstained: " + answer.limitationsOrEmpty());
    } else {
        System.out.println(answer.answer());
    }
}
```

## Authentication modes

| Builder | Behaviour |
| --- | --- |
| `.email("...@stu.example.edu")` | The SDK requests a token on first use, caches it, renews it one minute before expiry, and re-authenticates once if the service rejects it (`401`) before retrying the call. |
| `.token("...")` | A pre-issued bearer token you manage yourself. |
| `.email("...").accessCode("123456")` | Same as `.email(...)`, but each token request also carries the one-time mailbox-ownership code (deployments running with `puma.auth.ownership.mode=code`). |
| neither | Anonymous calls, which only work against a deployment running with `PUMA_AUTH_REQUIRED=false`. |

With ownership verification switched on, ask for the code first:

```java
try (PumaClient puma = PumaClient.builder().baseUrl("http://127.0.0.1:8080")
        .email("zhang@stu.pku.edu.cn").build()) {
    Challenge challenge = puma.challenge("zhang@stu.pku.edu.cn");   // anonymous, mails a code
    TokenResponse token = puma.createToken("zhang@stu.pku.edu.cn", "123456");
}
```

`challenge(...)` is deliberately sent **without** a token (the server verifies any token that *is*
presented, even on public routes, so a stale cached token would otherwise block the very call that
exists to get a new one). Codes are single use: `.accessCode(...)` is dropped automatically after
`revoke("mailbox")`, and a code is never reused for a renewal.

Tokens can be revoked server-side, which is what makes a leaked token recoverable:

```java
puma.revoke();            // only the token in use  -> {"revoked":1,"scope":"token"}
puma.revoke("mailbox");   // every token of the mailbox ("log out everywhere")
```

The SDK drops its cached token after either call, so the next request re-authenticates instead of
retrying a dead token.

Eligibility is enforced by the service, not the SDK: a non-student mailbox fails with
`PumaApiException.isIneligibleEmail()`. Call `puma.authPolicy()` to show the rule before asking a user
for an address.

## Methods

| Method | Route |
| --- | --- |
| `health()` | `GET /api/v1/health` |
| `strategies()` | `GET /api/v1/strategies` |
| `createToken(email)` | `POST /api/v1/auth/token` |
| `createToken(email, code)` | `POST /api/v1/auth/token` (with a mailbox-ownership code) |
| `challenge(email)` | `POST /api/v1/auth/challenge` (anonymous) |
| `revoke()` / `revoke(scope)` | `POST /api/v1/auth/revoke` |
| `me()` / `authPolicy()` | `GET /api/v1/auth/me`, `GET /api/v1/auth/policy` |
| `ask(Path \| byte[], filename, question, Strategy)` | `POST /api/v1/questions` |
| `history()` / `history(limit, offset)` | `GET /api/v1/questions` |
| `question(id)` / `deleteQuestion(id)` | `GET`/`DELETE /api/v1/questions/{id}` |
| `datasets()` | `GET /api/v1/datasets` |
| `records(Split, limit, offset)` | `GET /api/v1/datasets/records` |
| `datasetImage(recordId)` | `GET /api/v1/datasets/image` |
| `experiments()` / `startExperiment(request)` | `GET`/`POST /api/v1/experiments` |
| `experiment(id)` / `awaitExperiment(id, timeout)` | `GET /api/v1/experiments/{id}` |
| `select(experimentId, strategy)` | `POST /api/v1/experiments/{id}/select` |

```java
import static java.util.List.of;
import java.time.Duration;
import org.puma.sdk.Split;
import org.puma.sdk.model.Experiment;
import org.puma.sdk.model.ExperimentRequest;
import org.puma.sdk.model.RecordPage;

RecordPage page = puma.records(Split.VALIDATION, 20, 0);
byte[] png = puma.datasetImage(page.recordsOrEmpty().get(0).id());

Experiment queued = puma.startExperiment(ExperimentRequest.validation(of(Strategy.DIRECT_VQA, Strategy.RAG_VQA), 20));
Experiment finished = puma.awaitExperiment(queued.id(), Duration.ofMinutes(30));
Experiment.Result result = finished.result("rag_vqa");

// Lock the validation winner, then run the single permitted final test.
String selectionId = puma.select(finished.id(), Strategy.RAG_VQA).selectionId();
puma.startExperiment(ExperimentRequest.test(selectionId, Strategy.RAG_VQA, 200));
```

Response records follow the wire format field-for-field, with convenience accessors for the parts that
are easy to get wrong: `Answer.createdAtInstant()`, `Answer.didAbstain()`,
`Answer.limitationsOrEmpty()`, `Experiment.isTerminal()`, `Experiment.result(strategy)`,
`QuestionPage.totalCount()`, `RecordPage.recordsOrEmpty()`, `DataRecord.provenanceOrEmpty()`,
`Health.providerConfigured()`, `StrategyInfo.needsMeasurementWeights()`. `strategy` stays a `String` on
responses so a newer backend that adds a strategy does not break an older client, while `Strategy` is
used for requests. Unknown response fields are ignored rather than fatal, and a response field that is
absent stays `null`.

## Errors

```java
try {
    puma.ask(image, "question");
} catch (PumaApiException e) {                    // the service answered with an error
    if (e.isUnauthorized()) { ... }               // 401, token missing/expired/stale
    if (e.isIneligibleEmail()) { ... }            // 403, not a student mailbox
    if ("payload_too_large".equals(e.code())) { ... }
    if (e.isTransient()) { ... }                  // 503/504, safe to retry later
    System.err.println(e.status() + " " + e.code() + " " + e.getMessage());
} catch (PumaTransportException e) {              // no usable answer at all
    // unreachable host, timeout, interrupted, or a body that is not the documented
    // JSON — including valid JSON that does not match the documented shape
}
```

`PumaApiException` carries the stable `code` from the error envelope (see the contract's error table)
and treats the upstream's message as untrusted display text. `IllegalArgumentException` means the
*request* was wrong and nothing was sent: blank or over-long questions, images over 10 MiB, a bad id,
`limit`/`offset` outside the documented ranges (`PumaClient.MAX_PAGE_SIZE`, `PumaClient.MAX_OFFSET`), or
a `baseUrl` with credentials, a query string or a fragment.

## Retries and timeouts

- `requestTimeout` (default 5 minutes) is per attempt: a question can legitimately take minutes.
- `maxAttempts` (default 2) bounds every request.
- `GET` and `DELETE` are retried on connection failure, `429` and `5xx`, with bounded exponential
  backoff and honouring a small `Retry-After`.
- `POST` is retried only when the request provably never reached the service (connect failure). A
  submitted question is never silently duplicated into history: a `429` on `POST` is surfaced to you
  as a transient `PumaApiException` (see `isTransient()`), and you decide whether to ask again.
- A `401` against a managed token triggers exactly one re-authentication and retry.

## Lifecycle and threading

A `PumaClient` is immutable after `build()`, thread-safe, and holds a connection pool: create one per
backend and reuse it. Call `close()` (or use try-with-resources) when shutting down.
`awaitExperiment(id, timeout)` polls with `pollInterval` (default 500 ms) and raises
`PumaTransportException` if the run is still not terminal at the deadline.

## Verification

- `PumaClientTest` runs 10 tests against a `com.sun.net.httpserver` stub: token acquisition and reuse,
  refresh-after-401, error mapping, retry asymmetry between GET and POST, multipart contents,
  local validation, paging query strings, strategy/experiment decoding (including
  `numeric_within_2mm`) and `awaitExperiment` timeout behaviour.
- `scripts/sdk_smoke.java` drives the real backend end to end and is executed by `make smoke`
  (`scripts/smoke_api.py`), which asserts the SDK's answers against the same fixture pipeline the
  HTTP checks use.

## Not implemented

Institutional SSO/OIDC, and SDKs for other languages. Mailbox ownership verification and token
revocation exist on both sides (see above) but the ownership check is **off by default**, so against a
default deployment a token still proves only that the mailbox is eligible, not that the caller owns
it. Treat this SDK as a research-workbench client, not a clinical or multi-tenant interface.
