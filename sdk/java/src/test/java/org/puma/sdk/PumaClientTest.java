package org.puma.sdk;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Base64;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.Function;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.puma.sdk.model.Answer;
import org.puma.sdk.model.Challenge;
import org.puma.sdk.model.DataRecord;
import org.puma.sdk.model.Experiment;
import org.puma.sdk.model.QuestionPage;
import org.puma.sdk.model.RecordPage;
import org.puma.sdk.model.RevokeResult;
import org.puma.sdk.model.StrategyInfo;

/** SDK behaviour against a local stub of the documented API surface. */
class PumaClientTest {
    private static final byte[] PNG = Base64.getDecoder().decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aX1kAAAAASUVORK5CYII=");
    private static final String STUDENT = "zhang@stu.pku.edu.cn";

    private static final List<Call> CALLS = Collections.synchronizedList(new ArrayList<>());
    private static final AtomicInteger TOKEN_CALLS = new AtomicInteger();
    private static volatile Function<Call, Reply> handler = call -> new Reply(404, json("{}"));
    private static HttpServer server;

    @BeforeEach
    void reset() {
        CALLS.clear();
        TOKEN_CALLS.set(0);
        handler = call -> new Reply(404, json("{\"detail\":\"no stub\",\"code\":\"not_found\",\"status\":404}"));
    }

    @org.junit.jupiter.api.BeforeAll
    static void start() throws IOException {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.setExecutor(Executors.newVirtualThreadPerTaskExecutor());
        server.createContext("/", PumaClientTest::handle);
        server.start();
    }

    @AfterAll
    static void stop() {
        server.stop(0);
    }

    @Test
    void obtainsATokenOnceAndReusesItForBusinessCalls() {
        handler = call -> switch (call.path()) {
            case "/api/v1/auth/token" -> token(call, "token-1");
            case "/api/v1/questions" -> call.authorization().equals("Bearer token-1")
                    ? new Reply(200, json("{\"items\":[],\"total\":0,\"limit\":20,\"offset\":0}"))
                    : new Reply(401, json("{\"detail\":\"A valid bearer token is required\",\"code\":\"unauthorized\",\"status\":401}"));
            default -> new Reply(404, json("{}"));
        };
        try (PumaClient client = PumaClient.builder().baseUrl(baseUrl()).email(STUDENT).build()) {
            QuestionPage first = client.history();
            client.history(5, 10);
            assertThat(first.itemsOrEmpty()).isEmpty();
        }
        assertThat(TOKEN_CALLS.get()).isEqualTo(1);
        assertThat(callsTo("/api/v1/questions")).hasSize(2);
        assertThat(callsTo("/api/v1/questions").get(0).query()).isEqualTo("limit=20&offset=0");
        assertThat(callsTo("/api/v1/questions").get(1).query()).isEqualTo("limit=5&offset=10");
        assertThat(callsTo("/api/v1/questions").get(1).authorization()).isEqualTo("Bearer token-1");
    }

    @Test
    void refreshesTheTokenOnceAfterARejectionAndRetriesTheCall() {
        handler = call -> switch (call.path()) {
            case "/api/v1/auth/token" -> token(call, "token-" + (TOKEN_CALLS.get()));
            case "/api/v1/auth/me" -> call.authorization().equals("Bearer token-2")
                    ? new Reply(200, json("{\"email\":\"" + STUDENT + "\",\"authenticated\":true,\"policy\":\"p\"}"))
                    : new Reply(401, json("{\"detail\":\"token rotated\",\"code\":\"unauthorized\",\"status\":401}"));
            default -> new Reply(404, json("{}"));
        };
        try (PumaClient client = PumaClient.builder().baseUrl(baseUrl()).email(STUDENT).maxAttempts(3).build()) {
            assertThat(client.me().email()).isEqualTo(STUDENT);
        }
        // One initial token, one refreshed token after the 401.
        assertThat(TOKEN_CALLS.get()).isEqualTo(2);
        assertThat(callsTo("/api/v1/auth/me")).hasSize(2);
    }

    @Test
    void challengeIsAnonymousEvenWhenTheClientHoldsCredentials() {
        handler = call -> "/api/v1/auth/challenge".equals(call.path())
                ? new Reply(202, json("{\"email\":\"" + STUDENT
                        + "\",\"expires_at\":\"2026-09-29T08:05:00Z\",\"delivery\":\"email\"}"))
                : new Reply(404, json("{}"));
        try (PumaClient client = PumaClient.builder().baseUrl(baseUrl()).email(STUDENT).build()) {
            Challenge challenge = client.challenge(STUDENT);
            assertThat(challenge.email()).isEqualTo(STUDENT);
            assertThat(challenge.delivery()).isEqualTo("email");
            assertThat(challenge.expiresAtInstant()).isEqualTo(Instant.parse("2026-09-29T08:05:00Z"));
        }
        // 关键断言：请求不带令牌，也不该为了这次调用先去换一枚令牌（服务端连匿名路由上的坏令牌都会验）。
        assertThat(TOKEN_CALLS.get()).as("challenge 不该触发取令牌").isZero();
        Call call = callsTo("/api/v1/auth/challenge").get(0);
        assertThat(call.authorization()).isNull();
        assertThat(latin1(call.body())).contains(STUDENT);
    }

    @Test
    void exchangesAOneTimeCodeForAToken() {
        handler = call -> "/api/v1/auth/token".equals(call.path())
                ? token(call, "ignored")
                : new Reply(404, json("{}"));
        try (PumaClient client = PumaClient.builder().baseUrl(baseUrl()).maxAttempts(1).build()) {
            assertThat(client.createToken(STUDENT, "123456").token()).isEqualTo("token-1");
        }
        assertThat(latin1(callsTo("/api/v1/auth/token").get(0).body()))
                .contains(STUDENT).contains("\"code\":\"123456\"");
    }

    @Test
    void tokenManagerPresentsTheConfiguredCodeAndFailsClosedWithoutIt() {
        handler = call -> "/api/v1/auth/token".equals(call.path())
                ? (latin1(call.body()).contains("\"code\":\"654321\"")
                        ? token(call, "ignored")
                        : new Reply(401, json("{\"detail\":\"A valid code is required\",\"code\":\"unauthorized\",\"status\":401}")))
                : new Reply(200, json("{\"email\":\"" + STUDENT + "\",\"authenticated\":true,\"policy\":\"p\"}"));
        try (PumaClient client = PumaClient.builder().baseUrl(baseUrl()).email(STUDENT)
                .accessCode("654321").maxAttempts(1).build()) {
            assertThat(client.me().isAuthenticated()).isTrue();
        }
        assertThat(latin1(callsTo("/api/v1/auth/token").get(0).body())).contains("\"code\":\"654321\"");
    }

    @Test
    void revokeDropsTheCachedTokenSoTheNextCallReauthenticates() {
        handler = call -> switch (call.path()) {
            case "/api/v1/auth/token" -> token(call, "ignored");
            case "/api/v1/auth/revoke" -> new Reply(200, json("{\"revoked\":1,\"scope\":\"token\"}"));
            // 任何"token-N"都算有效：本用例考的是"吊销后换了一枚新令牌"，不是具体编号。
            case "/api/v1/auth/me" -> call.authorization() != null && call.authorization().startsWith("Bearer token-")
                    ? new Reply(200, json("{\"email\":\"" + STUDENT + "\",\"authenticated\":true,\"policy\":\"p\"}"))
                    : new Reply(401, json("{\"detail\":\"revoked\",\"code\":\"unauthorized\",\"status\":401}"));
            default -> new Reply(404, json("{}"));
        };
        try (PumaClient client = PumaClient.builder().baseUrl(baseUrl()).email(STUDENT).maxAttempts(3).build()) {
            assertThat(client.me().email()).isEqualTo(STUDENT);
            RevokeResult result = client.revoke();
            assertThat(result.count()).isEqualTo(1);
            assertThat(result.scope()).isEqualTo("token");
            assertThat(client.me().email()).as("吊销后必须重新认证，而不是拿死令牌继续打").isEqualTo(STUDENT);
        }
        assertThat(callsTo("/api/v1/auth/revoke").get(0).authorization()).isEqualTo("Bearer token-1");
        assertThat(TOKEN_CALLS.get()).isEqualTo(2);
    }

    @Test
    void revokeRejectsAnUnknownScopeWithoutCallingTheBackend() {
        try (PumaClient client = PumaClient.builder().baseUrl(baseUrl()).token("t").maxAttempts(1).build()) {
            assertThatThrownBy(() -> client.revoke("everything")).isInstanceOf(IllegalArgumentException.class);
        }
        assertThat(callsTo("/api/v1/auth/revoke")).isEmpty();
    }

    @Test
    void mailboxRevokeForgetsTheSpentOneTimeCode() {
        handler = call -> switch (call.path()) {
            case "/api/v1/auth/token" -> token(call, "ignored");
            case "/api/v1/auth/revoke" -> new Reply(200, json("{\"revoked\":2,\"scope\":\"mailbox\"}"));
            default -> new Reply(200, json("{\"email\":\"" + STUDENT + "\",\"authenticated\":true,\"policy\":\"p\"}"));
        };
        try (PumaClient client = PumaClient.builder().baseUrl(baseUrl()).email(STUDENT)
                .accessCode("111111").maxAttempts(1).build()) {
            assertThat(client.revoke("mailbox").count()).isEqualTo(2);
            // 吊销之后再看一次身份：这会触发一次新的取令牌，而且这次不能再带上那把已经用掉的码。
            assertThat(client.me().isAuthenticated()).isTrue();
        }
        List<Call> tokenCalls = callsTo("/api/v1/auth/token");
        assertThat(tokenCalls).isNotEmpty();
        assertThat(latin1(tokenCalls.get(tokenCalls.size() - 1).body()))
                .as("mailbox 范围吊销后，一次性码已经被用掉，不能再被复用")
                .doesNotContain("\"code\"");
    }

    @Test
    void mapsErrorBodiesToStableCodes() {
        handler = call -> new Reply(403,
                json("{\"detail\":\"Access is limited to student mailboxes\",\"code\":\"ineligible_email\",\"status\":403}"));
        try (PumaClient client = PumaClient.builder().baseUrl(baseUrl()).token("t").maxAttempts(1).build()) {
            assertThatThrownBy(() -> client.createToken("a@example.com"))
                    .isInstanceOf(PumaApiException.class)
                    .satisfies(thrown -> {
                        PumaApiException error = (PumaApiException) thrown;
                        assertThat(error.status()).isEqualTo(403);
                        assertThat(error.code()).isEqualTo("ineligible_email");
                        assertThat(error.isIneligibleEmail()).isTrue();
                        assertThat(error.isTransient()).isFalse();
                    });
        }
    }

    @Test
    void reportsUnreachableBackendAsTransportFailure() {
        try (PumaClient client = PumaClient.builder().baseUrl("http://127.0.0.1:1").token("t").maxAttempts(1).build()) {
            assertThatThrownBy(client::health).isInstanceOf(PumaTransportException.class);
        }
    }

    @Test
    void retriesIdempotentGetOnServerErrorsButNeverRepeatsASubmittedQuestion() {
        AtomicInteger attempts = new AtomicInteger();
        handler = call -> {
            int attempt = attempts.incrementAndGet();
            if (attempt == 1) {
                return new Reply(503, json("{\"detail\":\"Pipeline is unavailable\",\"code\":\"upstream_unavailable\",\"status\":503}"));
            }
            return new Reply(200, json("{\"status\":\"degraded\",\"service\":\"puma-backend\",\"pipeline\":{}}"));
        };
        try (PumaClient client = PumaClient.builder().baseUrl(baseUrl()).token("t").maxAttempts(3).build()) {
            assertThat(client.health().isDegraded()).isTrue();
        }
        assertThat(attempts.get()).isEqualTo(2);

        attempts.set(0);
        handler = call -> {
            attempts.incrementAndGet();
            return new Reply(503, json("{\"detail\":\"Provider is not configured\",\"code\":\"upstream_unavailable\",\"status\":503}"));
        };
        try (PumaClient client = PumaClient.builder().baseUrl(baseUrl()).token("t").maxAttempts(3).build()) {
            assertThatThrownBy(() -> client.ask(PNG, "scan.png", "这是哪个切面？", Strategy.STAGED_AGENT))
                    .isInstanceOf(PumaApiException.class)
                    .satisfies(thrown -> assertThat(((PumaApiException) thrown).code()).isEqualTo("upstream_unavailable"));
        }
        assertThat(attempts.get()).isEqualTo(1);
    }

    @Test
    void uploadsMultipartWithQuestionStrategyAndImageBytes() {
        handler = call -> new Reply(201, json(answerJson()));
        try (PumaClient client = PumaClient.builder().baseUrl(baseUrl()).token("t").maxAttempts(1).build()) {
            Answer answer = client.ask(PNG, "scan.png", "  这是胎儿的哪个切面？  ", Strategy.RAG_VQA);
            assertThat(answer.didAbstain()).isTrue();
            assertThat(answer.metrics().totalTokens()).isEqualTo(115);
            assertThat(answer.metrics().latencyMs()).isEqualTo(25.0);
            assertThat(answer.evidenceOrEmpty()).hasSize(1);
            assertThat(answer.measurementToolObservation()).containsEntry("head_circumference_mm", 271.4);
            assertThat(answer.createdAtInstant()).isEqualTo(Instant.parse("2026-09-25T08:00:00Z"));
        }
        Call call = callsTo("/api/v1/questions").get(0);
        assertThat(call.method()).isEqualTo("POST");
        assertThat(call.contentType()).startsWith("multipart/form-data; boundary=");
        String body = latin1(call.body());
        assertThat(body).contains("name=\"question\"").contains("name=\"strategy\"").contains("rag_vqa")
                .contains("filename=\"scan.png\"").contains("Content-Type: image/png");
        // The question is UTF-8 inside the multipart body and must have been stripped client-side.
        byte[] question = "这是胎儿的哪个切面？".getBytes(StandardCharsets.UTF_8);
        assertThat(indexOf(call.body(), question)).isGreaterThanOrEqualTo(0);
        assertThat(indexOf(call.body(), ("  " + "这是胎儿的哪个切面？").getBytes(StandardCharsets.UTF_8)))
                .isEqualTo(-1);
        assertThat(indexOf(call.body(), PNG)).isGreaterThanOrEqualTo(0);
    }

    @Test
    void validatesInputsLocallyWithoutTouchingTheNetwork() {
        try (PumaClient client = PumaClient.builder().baseUrl(baseUrl()).token("t").build()) {
            assertThatThrownBy(() -> client.ask(PNG, "a.png", "  ", Strategy.DIRECT_VQA))
                    .isInstanceOf(IllegalArgumentException.class);
            assertThatThrownBy(() -> client.ask(PNG, "a.png", "x".repeat(2001), Strategy.DIRECT_VQA))
                    .isInstanceOf(IllegalArgumentException.class);
            assertThatThrownBy(() -> client.ask(new byte[0], "a.png", "q", Strategy.DIRECT_VQA))
                    .isInstanceOf(IllegalArgumentException.class);
            assertThatThrownBy(() -> client.ask(new byte[(int) PumaClient.MAX_IMAGE_BYTES + 1], "a.png", "q", Strategy.DIRECT_VQA))
                    .isInstanceOf(IllegalArgumentException.class);
            assertThatThrownBy(() -> client.history(500, 0)).isInstanceOf(IllegalArgumentException.class);
            assertThatThrownBy(() -> client.history(20, PumaClient.MAX_OFFSET + 1))
                    .isInstanceOf(IllegalArgumentException.class);
            assertThatThrownBy(() -> client.question("../etc/passwd")).isInstanceOf(IllegalArgumentException.class);
            assertThatThrownBy(() -> client.records(null, 20, -1)).isInstanceOf(IllegalArgumentException.class);
            assertThatThrownBy(() -> client.records(null, 20, PumaClient.MAX_OFFSET + 1))
                    .isInstanceOf(IllegalArgumentException.class);
            assertThatThrownBy(() -> PumaClient.builder().baseUrl("ftp://host/db")).isInstanceOf(IllegalArgumentException.class);
            assertThatThrownBy(() -> PumaClient.builder().baseUrl("http://user:secret@host")).isInstanceOf(IllegalArgumentException.class);
            assertThatThrownBy(() -> PumaClient.builder().maxAttempts(0)).isInstanceOf(IllegalArgumentException.class);
        }
        assertThat(CALLS).isEmpty();
    }

    @Test
    void readsDatasetsAndImagesAndDeletesRecords() {
        handler = call -> switch (call.path()) {
            case "/api/v1/datasets/records" -> new Reply(200,
                    json("{\"records\":[{\"id\":\"r1\",\"source\":\"hc18\",\"question\":\"Q\",\"answer\":\"A\","
                            + "\"domain\":\"prenatal_visual\",\"split\":\"validation\",\"group_id\":\"g1\","
                            + "\"image_path\":\"raw/hc18/1.png\",\"annotation_type\":\"label_derived\","
                            + "\"modality\":\"ultrasound\",\"official_split\":\"training\","
                            + "\"provenance\":{\"synthetic\":true},\"extra\":1}],"
                            + "\"total\":1,\"limit\":5,\"offset\":10}"));
            case "/api/v1/datasets/image" -> new Reply(200, "image/png", PNG);
            case "/api/v1/questions/q1" -> new Reply(204, null, new byte[0]);
            default -> new Reply(404, json("{}"));
        };
        try (PumaClient client = PumaClient.builder().baseUrl(baseUrl()).token("t").build()) {
            RecordPage page = client.records(Split.VALIDATION, 5, 10);
            assertThat(page.totalCount()).isEqualTo(1);
            DataRecord record = page.recordsOrEmpty().get(0);
            assertThat(record.annotationType()).isEqualTo("label_derived");
            assertThat(record.modality()).isEqualTo("ultrasound");
            assertThat(record.officialSplit()).isEqualTo("training");
            assertThat(record.provenanceOrEmpty()).containsEntry("synthetic", true);
            assertThat(client.datasetImage("r1")).isEqualTo(PNG);
            client.deleteQuestion("q1");
        }
        assertThat(callsTo("/api/v1/datasets/records").get(0).query())
                .isEqualTo("limit=5&offset=10&split=validation");
        assertThat(callsTo("/api/v1/datasets/image").get(0).query()).isEqualTo("record_id=r1");
        Call delete = callsTo("/api/v1/questions/q1").get(0);
        assertThat(delete.method()).isEqualTo("DELETE");
        assertThat(delete.authorization()).isEqualTo("Bearer t");
    }

    @Test
    void listsStrategiesExperimentsAndAwaitsCompletion() {
        AtomicInteger polls = new AtomicInteger();
        handler = call -> switch (call.path()) {
            case "/api/v1/strategies" -> new Reply(200, json("{\"strategies\":["
                    + "{\"id\":\"direct_vqa\",\"name\":\"Direct VQA\",\"name_zh\":\"直接视觉问答\","
                    + "\"description\":\"baseline\",\"requires_measurement_weights\":false},"
                    + "{\"id\":\"tool_vqa\",\"name\":\"Measurement-tool VQA\",\"name_zh\":\"CV 测量工具问答\","
                    + "\"description\":\"tool\",\"requires_measurement_weights\":true}]}"));
            case "/api/v1/experiments" -> new Reply(202,
                    json("{\"id\":\"run-1\",\"status\":\"queued\",\"split\":\"validation\","
                            + "\"created_at\":\"2026-09-25T08:00:00Z\",\"strategies\":[\"direct_vqa\"],\"limit\":3}"));
            case "/api/v1/experiments/run-1" -> {
                int poll = polls.incrementAndGet();
                yield poll < 2
                        ? new Reply(200, json("{\"id\":\"run-1\",\"status\":\"running\",\"split\":\"validation\","
                                + "\"created_at\":\"2026-09-25T08:00:00Z\",\"strategies\":[\"direct_vqa\"],\"limit\":3,"
                                + "\"progress\":{\"completed\":1,\"total\":3}}"))
                        : new Reply(200, json("{\"id\":\"run-1\",\"status\":\"completed\",\"split\":\"validation\","
                                + "\"created_at\":\"2026-09-25T08:00:00Z\",\"strategies\":[\"direct_vqa\"],\"limit\":3,"
                                + "\"results\":[{\"strategy\":\"direct_vqa\",\"n\":3,\"groups\":3,\"exact_match\":0.0,"
                                + "\"token_f1\":0.073,\"coverage\":0.0,\"mean_latency_ms\":1200.5,\"total_tokens\":900,"
                                + "\"calls\":3,\"errors\":0,\"transport_errors\":1,\"token_f1_ci95\":[0.0,0.2],"
                                + "\"numeric_within_2mm\":0.5,\"numeric_mae_mm\":3.2,\"numeric_n\":4}]}"));
            }
            case "/api/v1/experiments/run-1/select" -> new Reply(200, json("{\"selection_id\":\"sel-1\","
                    + "\"strategy\":\"direct_vqa\",\"manifest_version\":\"m1\",\"model\":\"demo\"}"));
            default -> new Reply(404, json("{}"));
        };
        try (PumaClient client = PumaClient.builder().baseUrl(baseUrl()).token("t")
                .pollInterval(Duration.ofMillis(1)).build()) {
            List<StrategyInfo> strategies = client.strategies();
            assertThat(strategies).hasSize(2);
            assertThat(strategies.get(0).strategy()).isEqualTo(Strategy.DIRECT_VQA);
            assertThat(strategies.get(1).nameZh()).isEqualTo("CV 测量工具问答");
            assertThat(strategies.get(1).needsMeasurementWeights()).isTrue();

            Experiment queued = client.startExperiment(
                    org.puma.sdk.model.ExperimentRequest.validation(List.of(Strategy.DIRECT_VQA), 3));
            assertThat(queued.status()).isEqualTo("queued");
            assertThat(queued.isTerminal()).isFalse();

            Experiment finished = client.awaitExperiment("run-1", Duration.ofSeconds(5));
            assertThat(finished.isTerminal()).isTrue();
            Experiment.Result result = finished.result("direct_vqa");
            assertThat(result.transportErrors()).isEqualTo(1);
            assertThat(result.tokenF1Ci95()).containsExactly(0.0, 0.2);
            assertThat(result.numericWithin2mm()).isEqualTo(0.5);
            assertThat(result.numericMaeMm()).isEqualTo(3.2);

            assertThat(client.select("run-1", Strategy.DIRECT_VQA).selectionId()).isEqualTo("sel-1");
        }
        assertThat(callsTo("/api/v1/experiments").get(0).method()).isEqualTo("POST");
        assertThat(latin1(callsTo("/api/v1/experiments").get(0).body()))
                .isEqualTo("{\"split\":\"validation\",\"strategies\":[\"direct_vqa\"],\"limit\":3}");
        assertThat(latin1(callsTo("/api/v1/experiments/run-1/select").get(0).body()))
                .isEqualTo("{\"strategy\":\"direct_vqa\"}");
    }

    @Test
    void awaitExperimentFailsWhenTheRunNeverFinishes() {
        handler = call -> new Reply(200, json("{\"id\":\"run-2\",\"status\":\"running\",\"split\":\"validation\","
                + "\"created_at\":\"2026-09-25T08:00:00Z\",\"strategies\":[\"direct_vqa\"],\"limit\":3}"));
        try (PumaClient client = PumaClient.builder().baseUrl(baseUrl()).token("t")
                .pollInterval(Duration.ofMillis(1)).build()) {
            assertThatThrownBy(() -> client.awaitExperiment("run-2", Duration.ofMillis(80)))
                    .isInstanceOf(PumaTransportException.class)
                    .hasMessageContaining("still running");
        }
    }

    private static Reply token(Call call, String ignored) {
        // Number the issued tokens in the order they are requested, so the stub can expect the
        // refreshed token after the transport invalidates a rejected one.
        int issued = TOKEN_CALLS.incrementAndGet();
        return new Reply(200, json("{\"email\":\"" + STUDENT + "\",\"token\":\"token-" + issued
                + "\",\"token_type\":\"Bearer\",\"expires_at\":\"2999-01-01T00:00:00Z\",\"policy\":\"p\"}"));
    }

    private static String answerJson() {
        return """
                {"id":"q1","question":"这是胎儿的哪个切面？","image_name":"scan.png",
                 "created_at":"2026-09-25T08:00:00Z","answer":"图像信息不足，无法确认切面。","abstained":true,
                 "limitations":["需要完整检查"],
                 "evidence":[{"id":"e1","source":"obstetric_text","text":"参考","score":0.5}],
                 "stages":[{"name":"observe","status":"ok","summary":"切面模糊","latency_ms":10.0}],
                 "metrics":{"latency_ms":25,"prompt_tokens":100,"completion_tokens":15,"total_tokens":115,
                            "calls":1,"usage_complete":true},
                 "strategy":"rag_vqa","model":"test-multimodal",
                 "measurement_tool_observation":{"head_circumference_mm":271.4,"coverage":0.8},
                 "unknown_future_field":"ignored"}
                """;
    }

    private static void handle(HttpExchange exchange) throws IOException {
        try (exchange) {
            byte[] body = exchange.getRequestBody().readAllBytes();
            Call call = new Call(exchange.getRequestMethod(), exchange.getRequestURI().getPath(),
                    exchange.getRequestURI().getRawQuery(), exchange.getRequestHeaders().getFirst("Authorization"),
                    exchange.getRequestHeaders().getFirst("Content-Type"), body);
            CALLS.add(call);
            Reply reply = handler.apply(call);
            if (reply.body() == null || reply.status() == 204 || reply.status() == 304) {
                exchange.sendResponseHeaders(reply.status(), -1);
                return;
            }
            exchange.getResponseHeaders().set("Content-Type", reply.contentType());
            exchange.sendResponseHeaders(reply.status(), reply.body().length);
            exchange.getResponseBody().write(reply.body());
        }
    }

    private static String baseUrl() {
        return "http://127.0.0.1:" + server.getAddress().getPort();
    }

    private static List<Call> callsTo(String path) {
        return CALLS.stream().filter(call -> call.path().equals(path)).toList();
    }

    private static byte[] json(String value) {
        return value.getBytes(StandardCharsets.UTF_8);
    }

    private static String latin1(byte[] value) {
        return new String(value, StandardCharsets.ISO_8859_1);
    }

    private static int indexOf(byte[] haystack, byte[] needle) {
        outer:
        for (int start = 0; start + needle.length <= haystack.length; start++) {
            for (int offset = 0; offset < needle.length; offset++) {
                if (haystack[start + offset] != needle[offset]) {
                    continue outer;
                }
            }
            return start;
        }
        return -1;
    }

    private record Call(String method, String path, String query, String authorization, String contentType,
            byte[] body) {
    }

    private record Reply(int status, String contentType, byte[] body) {
        Reply(int status, byte[] body) {
            this(status, "application/json", body);
        }
    }
}
