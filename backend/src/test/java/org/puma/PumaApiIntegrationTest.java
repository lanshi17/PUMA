package org.puma;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.multipart;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.Base64;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.puma.questions.QuestionRecord;
import org.puma.questions.QuestionRepository;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.MediaType;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

@SpringBootTest(properties = {
        "spring.datasource.url=jdbc:h2:mem:puma-test;DB_CLOSE_DELAY=-1",
        "spring.jpa.hibernate.ddl-auto=create-drop", "puma.pipeline-timeout-seconds=1"
})
@AutoConfigureMockMvc
class PumaApiIntegrationTest {
    private static final byte[] PNG = Base64.getDecoder().decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aX1kAAAAASUVORK5CYII=");
    private static final String ANSWER = """
            {"answer":"图像信息不足，无法确认切面。","abstained":true,
             "limitations":["需要完整检查"],"evidence":[],"stages":[],
             "metrics":{"latency_ms":25,"prompt_tokens":100,"completion_tokens":15,"total_tokens":115,"calls":1},
             "strategy":"staged_agent","model":"test-multimodal"}
            """;
    private static final AtomicReference<StubReply> REPLY = new AtomicReference<>();
    private static final AtomicReference<CapturedRequest> CAPTURE = new AtomicReference<>();
    private static final AtomicInteger CALLS = new AtomicInteger();
    private static final HttpServer UPSTREAM = startUpstream();

    @Autowired MockMvc mvc;
    @Autowired ObjectMapper mapper;
    @Autowired QuestionRepository repository;

    @DynamicPropertySource
    static void pipelineProperties(DynamicPropertyRegistry registry) {
        registry.add("puma.pipeline-url", () -> "http://127.0.0.1:" + UPSTREAM.getAddress().getPort());
    }

    @BeforeEach
    void reset() {
        repository.deleteAll();
        REPLY.set(new StubReply(200, "application/json", ANSWER.getBytes(StandardCharsets.UTF_8), 0));
        CAPTURE.set(null);
        CALLS.set(0);
    }

    @AfterAll
    static void stop() {
        UPSTREAM.stop(0);
    }

    @Test
    void questionForwardsBase64AndPersistsCompleteResponse() throws Exception {
        String response = mvc.perform(multipart("/api/questions")
                        .file(image("../../sensitive/ultrasound.png", "image/png", PNG))
                        .param("question", "  这是胎儿的哪个切面？  "))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.id").isNotEmpty())
                .andExpect(jsonPath("$.image_name").value("ultrasound.png"))
                .andExpect(jsonPath("$.question").value("这是胎儿的哪个切面？"))
                .andExpect(jsonPath("$.created_at").isNotEmpty())
                .andExpect(jsonPath("$.abstained").value(true))
                .andReturn().getResponse().getContentAsString(StandardCharsets.UTF_8);
        JsonNode saved = mapper.readTree(response);
        JsonNode sent = mapper.readTree(CAPTURE.get().body());
        assertThat(CAPTURE.get().path()).isEqualTo("/v1/answer");
        assertThat(CAPTURE.get().method()).isEqualTo("POST");
        assertThat(sent.path("strategy").asString()).isEqualTo("staged_agent");
        assertThat(sent.path("image_mime").asString()).isEqualTo("image/png");
        assertThat(Base64.getDecoder().decode(sent.path("image_base64").asString())).isEqualTo(PNG);
        assertThat(sent.has("image_path")).isFalse();
        assertThat(repository.count()).isEqualTo(1);
        mvc.perform(get("/api/questions")).andExpect(status().isOk())
                .andExpect(jsonPath("$[0].id").value(saved.path("id").asString()))
                .andExpect(jsonPath("$[0].answer").value("图像信息不足，无法确认切面。"))
                .andExpect(jsonPath("$[0].metrics.total_tokens").value(115));
    }

    @Test
    void historyIsNewestFirstAndBoundedToFifty() throws Exception {
        for (int index = 0; index < 55; index++) {
            repository.save(new QuestionRecord("record-" + index, Instant.parse("2026-01-01T00:00:00Z").plusSeconds(index),
                    "{\"id\":\"record-" + index + "\"}"));
        }
        mvc.perform(get("/api/questions")).andExpect(status().isOk())
                .andExpect(jsonPath("$.length()").value(50))
                .andExpect(jsonPath("$[0].id").value("record-54"))
                .andExpect(jsonPath("$[49].id").value("record-5"));
    }

    @Test
    void providerNotConfiguredIs503AndDoesNotCreateHistory() throws Exception {
        reply(503, "{\"detail\":\"OpenAI-compatible provider is not configured\"}");
        mvc.perform(multipart("/api/questions").file(image()).param("question", "检查切面"))
                .andExpect(status().isServiceUnavailable())
                .andExpect(jsonPath("$.detail").value("OpenAI-compatible provider is not configured"))
                .andExpect(jsonPath("$.answer").doesNotExist());
        assertThat(repository.count()).isZero();
    }

    @Test
    void preservesUpstreamValidationStatus() throws Exception {
        reply(422, "{\"detail\":\"Image cannot be decoded\"}");
        mvc.perform(multipart("/api/questions").file(image()).param("question", "检查切面"))
                .andExpect(status().isUnprocessableContent())
                .andExpect(jsonPath("$.detail").value("Image cannot be decoded"));
        assertThat(repository.count()).isZero();
    }

    @Test
    void upstreamTimeoutReturns504WithoutHistory() throws Exception {
        REPLY.set(new StubReply(200, "application/json", ANSWER.getBytes(StandardCharsets.UTF_8), 1600));
        mvc.perform(multipart("/api/questions").file(image()).param("question", "检查切面"))
                .andExpect(status().isGatewayTimeout())
                .andExpect(jsonPath("$.detail").value("Pipeline is unavailable or timed out"));
        assertThat(repository.count()).isZero();
    }

    @Test
    void malformedSuccessAndSensitiveFailureDoNotLeakOrPersist() throws Exception {
        reply(200, "{\"answer\":\"incomplete\"}");
        mvc.perform(multipart("/api/questions").file(image()).param("question", "检查切面"))
                .andExpect(status().isBadGateway());
        reply(500, "{\"detail\":\"Authorization: Bearer sk-secret-value\"}");
        mvc.perform(multipart("/api/questions").file(image()).param("question", "检查切面"))
                .andExpect(status().isInternalServerError())
                .andExpect(jsonPath("$.detail").value("Pipeline request failed"));
        assertThat(repository.count()).isZero();
    }

    @Test
    void rejectsInvalidQuestionsAndImagesBeforeCallingPipeline() throws Exception {
        mvc.perform(multipart("/api/questions").file(image()).param("question", "  "))
                .andExpect(status().isBadRequest());
        mvc.perform(multipart("/api/questions").file(image()).param("question", "x".repeat(2001)))
                .andExpect(status().isBadRequest());
        mvc.perform(multipart("/api/questions").file(image()).param("question", "Q").param("strategy", "unknown"))
                .andExpect(status().isBadRequest());
        mvc.perform(multipart("/api/questions").file(image("x.png", "image/png", new byte[0])).param("question", "Q"))
                .andExpect(status().isBadRequest());
        mvc.perform(multipart("/api/questions").file(image("x.svg", "image/svg+xml", PNG)).param("question", "Q"))
                .andExpect(status().isUnsupportedMediaType());
        mvc.perform(multipart("/api/questions").file(image("x.png", "image/png", "not an image".getBytes())).param("question", "Q"))
                .andExpect(status().isUnsupportedMediaType());
        mvc.perform(multipart("/api/questions").file(image("x.png", "image/png", new byte[10 * 1024 * 1024 + 1])).param("question", "Q"))
                .andExpect(status().isContentTooLarge());
        mvc.perform(multipart("/api/questions").param("question", "Q"))
                .andExpect(status().isBadRequest()).andExpect(jsonPath("$.detail").isString());
        assertThat(CALLS.get()).isZero();
        assertThat(repository.count()).isZero();
    }

    @Test
    void healthWhitelistsProviderInformationAndReportsOutage() throws Exception {
        reply(200, """
                {"status":"ok","provider_configured":false,"model":"demo-model",
                 "strategies":["direct_vqa"],"api_key":"must-not-be-public"}
                """);
        mvc.perform(get("/api/health")).andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("ok"))
                .andExpect(jsonPath("$.pipeline.provider_configured").value(false))
                .andExpect(jsonPath("$.pipeline.api_key").doesNotExist());
        reply(503, "{\"detail\":\"Service unavailable\"}");
        mvc.perform(get("/api/health")).andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("degraded"))
                .andExpect(jsonPath("$.pipeline.status").value("unavailable"));
    }

    @Test
    void datasetProxiesCountsAndRecordsAndValidatesFilters() throws Exception {
        reply(200, "{\"sources\":[],\"summary\":{\"total\":0},\"manifest_version\":null,\"warnings\":[]}");
        mvc.perform(get("/api/datasets")).andExpect(status().isOk())
                .andExpect(jsonPath("$.summary.total").value(0));
        assertThat(CAPTURE.get().path()).isEqualTo("/v1/datasets");
        reply(200, "{\"records\":[],\"total\":0}");
        mvc.perform(get("/api/datasets/records").param("split", "test").param("limit", "12"))
                .andExpect(status().isOk()).andExpect(jsonPath("$.total").value(0));
        assertThat(CAPTURE.get().query()).isEqualTo("split=test&limit=12");
        int priorCalls = CALLS.get();
        mvc.perform(get("/api/datasets/records").param("limit", "1000")).andExpect(status().isBadRequest());
        mvc.perform(get("/api/datasets/records").param("limit", "bad")).andExpect(status().isBadRequest());
        mvc.perform(get("/api/datasets/records").param("split", "unknown")).andExpect(status().isBadRequest());
        assertThat(CALLS.get()).isEqualTo(priorCalls);
    }

    @Test
    void imageProxyUsesEncodedRecordIdAndRejectsUnexpectedContent() throws Exception {
        REPLY.set(new StubReply(200, "image/png", PNG, 0));
        mvc.perform(get("/api/datasets/image").param("record_id", "a&path=/etc/passwd"))
                .andExpect(status().isOk()).andExpect(content().bytes(PNG))
                .andExpect(header().string("X-Content-Type-Options", "nosniff"));
        assertThat(CAPTURE.get().path()).isEqualTo("/v1/datasets/image");
        assertThat(CAPTURE.get().query()).doesNotContain("&path=");
        reply(200, "{\"detail\":\"not an image\"}");
        mvc.perform(get("/api/datasets/image").param("record_id", "record-1"))
                .andExpect(status().isBadGateway());
        reply(404, "{\"detail\":\"Record has no image\"}");
        mvc.perform(get("/api/datasets/image").param("record_id", "missing"))
                .andExpect(status().isNotFound()).andExpect(jsonPath("$.detail").value("Record has no image"));
    }

    @Test
    void experimentCreationAndSelectionProxyContract() throws Exception {
        reply(202, "{\"id\":\"run-1\",\"status\":\"queued\",\"split\":\"validation\"}");
        mvc.perform(post("/api/experiments").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"split\":\"validation\",\"strategies\":[\"direct_vqa\",\"rag_vqa\"],\"limit\":20}"))
                .andExpect(status().isAccepted()).andExpect(jsonPath("$.id").value("run-1"));
        assertThat(CAPTURE.get().path()).isEqualTo("/v1/experiments");
        reply(200, "{\"id\":\"run-1\",\"status\":\"completed\"}");
        mvc.perform(get("/api/experiments/run-1")).andExpect(status().isOk());
        assertThat(CAPTURE.get().path()).isEqualTo("/v1/experiments/run-1");
        reply(200, "{\"selection_id\":\"selection-1\",\"strategy\":\"rag_vqa\"}");
        mvc.perform(post("/api/experiments/run-1/select").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"strategy\":\"rag_vqa\"}"))
                .andExpect(status().isOk()).andExpect(jsonPath("$.selection_id").value("selection-1"));
        assertThat(CAPTURE.get().path()).isEqualTo("/v1/experiments/run-1/select");
        reply(200, "[]");
        mvc.perform(get("/api/experiments")).andExpect(status().isOk()).andExpect(content().json("[]"));
    }

    @Test
    void experimentsRejectInvalidRequestsAndRequireFrozenTestSelection() throws Exception {
        for (String invalid : new String[] {
                "{}", "{\"split\":\"train\",\"strategies\":[\"direct_vqa\"],\"limit\":1}",
                "{\"split\":\"validation\",\"strategies\":[\"direct_vqa\"],\"limit\":201}",
                "{\"split\":\"validation\",\"strategies\":[\"direct_vqa\",\"direct_vqa\"],\"limit\":1}",
                "{\"split\":\"validation\",\"strategies\":[\"unknown\"],\"limit\":1}"
        }) {
            mvc.perform(post("/api/experiments").contentType(MediaType.APPLICATION_JSON).content(invalid))
                    .andExpect(status().isBadRequest()).andExpect(jsonPath("$.detail").isString());
        }
        mvc.perform(post("/api/experiments").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"split\":\"test\",\"strategies\":[\"direct_vqa\"],\"limit\":1}"))
                .andExpect(status().isUnprocessableContent());
        assertThat(CALLS.get()).isZero();
        reply(409, "{\"detail\":\"Dataset changed after selection\"}");
        mvc.perform(post("/api/experiments").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"split\":\"test\",\"strategies\":[\"direct_vqa\"],\"limit\":1,\"selection_id\":\"selection-1\"}"))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.detail").value("Dataset changed after selection"));
    }

    @Test
    void oversizedExperimentJsonAndUnsupportedMethodsHaveConsistentErrors() throws Exception {
        mvc.perform(post("/api/experiments").contentType(MediaType.APPLICATION_JSON).content(" ".repeat(65537)))
                .andExpect(status().isContentTooLarge())
                .andExpect(jsonPath("$.detail").value("Experiment JSON must be at most 64 KiB"));
        mvc.perform(delete("/api/questions")).andExpect(status().isMethodNotAllowed())
                .andExpect(jsonPath("$.detail").value("Method not allowed for this resource"));
        assertThat(CALLS.get()).isZero();
    }

    private static MockMultipartFile image() {
        return image("ultrasound.png", "image/png", PNG);
    }

    private static MockMultipartFile image(String name, String mime, byte[] data) {
        return new MockMultipartFile("image", name, mime, data);
    }

    private static void reply(int status, String json) {
        REPLY.set(new StubReply(status, "application/json", json.getBytes(StandardCharsets.UTF_8), 0));
    }

    private static HttpServer startUpstream() {
        try {
            HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
            server.setExecutor(Executors.newVirtualThreadPerTaskExecutor());
            server.createContext("/", PumaApiIntegrationTest::handleUpstream);
            server.start();
            return server;
        } catch (IOException exception) {
            throw new IllegalStateException(exception);
        }
    }

    private static void handleUpstream(HttpExchange exchange) throws IOException {
        try (exchange) {
            CALLS.incrementAndGet();
            CAPTURE.set(new CapturedRequest(exchange.getRequestMethod(), exchange.getRequestURI().getPath(),
                    exchange.getRequestURI().getRawQuery(), new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8)));
            StubReply response = REPLY.get();
            if (response.delayMillis() > 0) {
                try {
                    Thread.sleep(response.delayMillis());
                } catch (InterruptedException exception) {
                    Thread.currentThread().interrupt();
                }
            }
            exchange.getResponseHeaders().set("Content-Type", response.contentType());
            exchange.sendResponseHeaders(response.status(), response.body().length);
            exchange.getResponseBody().write(response.body());
        }
    }

    private record StubReply(int status, String contentType, byte[] body, int delayMillis) {}
    private record CapturedRequest(String method, String path, String query, String body) {}
}
