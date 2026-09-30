package org.puma.sdk;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Base64;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.Function;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

/**
 * SPEC S13 / F6 / F7: what a hostile or broken backend must NOT be able to do to the client —
 * produce a half-decoded object, keep it retrying forever, or inject a header through a file name.
 *
 * <p>The exception contract is the interesting part: the SDK documents {@link PumaApiException}
 * (the service answered with an error) and {@link PumaTransportException} (the SDK could not turn
 * the exchange into a value). A raw Jackson exception is neither, so a caller cannot branch on it.
 */
class PumaClientAdversarialTest {
    private static final String STUDENT = "zhang@stu.pku.edu.cn";
    private static final byte[] PNG = Base64.getDecoder().decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aX1kAAAAASUVORK5CYII=");
    private static final List<Call> CALLS = Collections.synchronizedList(new ArrayList<>());
    private static final AtomicInteger ATTEMPTS = new AtomicInteger();
    private static volatile Function<Call, Reply> handler = call -> new Reply(404, json("{}"));
    private static HttpServer server;

    @BeforeAll
    static void start() throws IOException {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.setExecutor(Executors.newVirtualThreadPerTaskExecutor());
        server.createContext("/", PumaClientAdversarialTest::handle);
        server.start();
    }

    @AfterAll
    static void stop() {
        server.stop(0);
    }

    @BeforeEach
    void reset() {
        CALLS.clear();
        ATTEMPTS.set(0);
        handler = call -> new Reply(404, json("{}"));
    }

    @Test
    void bodiesThatAreNotJsonBecomeTransportFailures() {
        handler = call -> new Reply(200, "this is not json".getBytes(StandardCharsets.UTF_8));
        try (PumaClient client = PumaClient.builder().baseUrl(baseUrl()).token("t").maxAttempts(1).build()) {
            assertThatThrownBy(client::health).isInstanceOf(PumaTransportException.class);
        }
    }

    @Test
    void validJsonWithTheWrongShapeBecomesATransportFailureNotARawJacksonError() {
        handler = call -> switch (call.path()) {
            case "/api/v1/health" -> new Reply(200, json("{\"status\":42,\"service\":[],\"strategies\":{}}"));
            case "/api/v1/questions" -> new Reply(200, json("{\"items\":42,\"total\":\"many\",\"limit\":1,\"offset\":0}"));
            default -> new Reply(200, json("{\"id\":{\"nested\":true}}"));
        };
        try (PumaClient client = PumaClient.builder().baseUrl(baseUrl()).token("t").maxAttempts(1).build()) {
            assertThatThrownBy(client::health).isInstanceOf(PumaTransportException.class);
            assertThatThrownBy(client::history).isInstanceOf(PumaTransportException.class);
            assertThatThrownBy(() -> client.question("q1")).isInstanceOf(PumaTransportException.class);
        }
    }

    @Test
    void untrustedUpstreamTextIsBoundedInExceptionMessages() {
        // 600 与 10000 都要钉：只测 10KB 时，把阈值从 500 放宽到 5000 也"看起来是对的"。
        for (String huge : new String[] {"x".repeat(600), "x".repeat(10_000)}) {
            handler = call -> new Reply(500, json("{\"detail\":\"" + huge + "\",\"code\":\"upstream_error\",\"status\":500}"));
            try (PumaClient client = PumaClient.builder().baseUrl(baseUrl()).token("t").maxAttempts(1).build()) {
                PumaApiException error = org.assertj.core.api.Assertions.catchThrowableOfType(
                        client::health, PumaApiException.class);
                assertThat(error).isNotNull();
                assertThat(error.status()).isEqualTo(500);
                assertThat(error.getMessage()).as("上游原文必须被截断（%d 字符），不得进入异常消息", huge.length())
                        .doesNotContain(huge)
                        .isEqualTo("PUMA request failed with HTTP 500");
            }
        }
    }

    @Test
    void aPersistentlyRejectedTokenStopsAfterABoundedNumberOfAttempts() {
        handler = call -> switch (call.path()) {
            case "/api/v1/auth/token" -> new Reply(200, json("{\"email\":\"" + STUDENT + "\",\"token\":\"t-"
                    + ATTEMPTS.incrementAndGet() + "\",\"token_type\":\"Bearer\","
                    + "\"expires_at\":\"2999-01-01T00:00:00Z\",\"policy\":\"p\"}"));
            case "/api/v1/auth/me" -> new Reply(401,
                    json("{\"detail\":\"A valid bearer token is required\",\"code\":\"unauthorized\",\"status\":401}"));
            default -> new Reply(404, json("{}"));
        };
        try (PumaClient client = PumaClient.builder().baseUrl(baseUrl()).email(STUDENT).maxAttempts(3).build()) {
            assertThatThrownBy(client::me).isInstanceOf(PumaApiException.class)
                    .satisfies(thrown -> assertThat(((PumaApiException) thrown).status()).isEqualTo(401));
        }
        // 一次初始取令牌 + 一次 401 后的重取；业务调用两次后放弃，绝不无限循环。
        assertThat(callsTo("/api/v1/auth/token")).hasSize(2);
        assertThat(callsTo("/api/v1/auth/me")).hasSize(2);
    }

    @Test
    void aThrottledQuestionIsNeverSubmittedTwice() {
        // 独立验证者 D6：POST 撞到 429 不得自动重发 —— 那正是"同一道题被悄悄提交两次"的入口。
        handler = call -> new Reply(429,
                json("{\"detail\":\"slow down\",\"code\":\"rate_limited\",\"status\":429}"));
        try (PumaClient client = PumaClient.builder().baseUrl(baseUrl()).token("t").maxAttempts(3).build()) {
            assertThatThrownBy(() -> client.ask(PNG, "scan.png", "Q", Strategy.DIRECT_VQA))
                    .isInstanceOf(PumaApiException.class)
                    .satisfies(thrown -> {
                        assertThat(((PumaApiException) thrown).status()).isEqualTo(429);
                        assertThat(((PumaApiException) thrown).isTransient()).isTrue();
                    });
        }
        assertThat(callsTo("/api/v1/questions")).as("429 上的 POST 必须只发一次").hasSize(1);
    }

    @Test
    void aThrottledReadIsStillRetried() {
        // 反向对照：可安全重放的 GET 仍然必须在 429 上重试，否则"修复"就变成了"取消重试"。
        handler = call -> new Reply(429,
                json("{\"detail\":\"slow down\",\"code\":\"rate_limited\",\"status\":429}"));
        try (PumaClient client = PumaClient.builder().baseUrl(baseUrl()).token("t").maxAttempts(3).build()) {
            assertThatThrownBy(client::health).isInstanceOf(PumaApiException.class);
        }
        assertThat(callsTo("/api/v1/health")).hasSize(3);
    }

    @Test
    void aHostileFileNameCannotInjectAMultipartHeaderOrPart() {
        handler = call -> new Reply(200, json("""
                {"id":"q1","question":"Q","image_name":"scan.png","created_at":"2026-09-25T08:00:00Z",
                 "answer":"ok","abstained":false,"limitations":[],"evidence":[],"stages":[],
                 "metrics":{"latency_ms":1,"prompt_tokens":1,"completion_tokens":1,"total_tokens":2,"calls":1},
                 "strategy":"direct_vqa","model":"test"}
                """));
        String hostile = "a\".png\r\nX-Injected: 1\r\n\r\n--puma-fake";
        try (PumaClient client = PumaClient.builder().baseUrl(baseUrl()).token("t").maxAttempts(1).build()) {
            assertThat(client.ask(PNG, hostile, "Q", Strategy.DIRECT_VQA).answer()).isEqualTo("ok");
        }
        String body = latin1(callsTo("/api/v1/questions").get(0).body());
        // 注入的形态是在文件名里塞 CRLF 再加一个头/一个 part；两者都必须不成立。
        assertThat(body).doesNotContain("\r\nX-Injected");
        assertThat(body).doesNotContain("--puma-fake\r\n");
        assertThat(body.lines()).noneMatch(line -> line.startsWith("X-Injected"));
        assertThat(body.split("Content-Disposition: form-data", -1)).hasSize(4);
        assertThat(body).contains("filename=\"a_.png__X-Injected: 1____--puma-fake\"");
    }

    private static void handle(HttpExchange exchange) throws IOException {
        try (exchange) {
            byte[] body = exchange.getRequestBody().readAllBytes();
            Call call = new Call(exchange.getRequestMethod(), exchange.getRequestURI().getPath(),
                    exchange.getRequestHeaders().getFirst("Content-Type"), body);
            CALLS.add(call);
            Reply reply = handler.apply(call);
            exchange.getResponseHeaders().set("Content-Type", reply.contentType());
            exchange.sendResponseHeaders(reply.status(), reply.body().length);
            exchange.getResponseBody().write(reply.body());
        }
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

    private static String baseUrl() {
        return "http://127.0.0.1:" + server.getAddress().getPort();
    }

    private record Call(String method, String path, String contentType, byte[] body) {}

    private record Reply(int status, String contentType, byte[] body) {
        Reply(int status, byte[] body) {
            this(status, "application/json", body);
        }
    }
}
