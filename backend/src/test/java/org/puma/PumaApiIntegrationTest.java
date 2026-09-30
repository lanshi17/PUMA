package org.puma;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.multipart;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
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
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Random;
import java.util.Set;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.puma.auth.TokenService;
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
import org.springframework.test.web.servlet.request.MockHttpServletRequestBuilder;
import org.springframework.test.web.servlet.request.MockMultipartHttpServletRequestBuilder;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

@SpringBootTest(properties = {
        "spring.datasource.url=jdbc:h2:mem:puma-test;DB_CLOSE_DELAY=-1",
        "spring.jpa.hibernate.ddl-auto=create-drop", "puma.pipeline-timeout-seconds=1",
        "puma.auth.required=true", "puma.auth.secret=test-only-secret-that-is-long-enough-1234"
})
@AutoConfigureMockMvc
class PumaApiIntegrationTest {
    private static final String STUDENT = "student@stu.puma.edu.cn";
    private static final String PEER = "peer@stu.puma.edu.cn";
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
    @Autowired TokenService tokens;

    private String token;
    private String peerToken;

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
        token = tokens.issue(STUDENT, Instant.now()).token();
        peerToken = tokens.issue(PEER, Instant.now()).token();
    }

    @AfterAll
    static void stop() {
        UPSTREAM.stop(0);
    }

    @Test
    void questionForwardsBase64AndPersistsCompleteResponse() throws Exception {
        String response = mvc.perform(authed(multipart("/api/v1/questions")
                        .file(image("../../sensitive/ultrasound.png", "image/png", PNG))
                        .param("question", "  这是胎儿的哪个切面？  ")))
                .andExpect(status().isCreated())
                .andExpect(header().exists("Location"))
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
        mvc.perform(authed(get("/api/v1/questions"))).andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(1))
                .andExpect(jsonPath("$.limit").value(20))
                .andExpect(jsonPath("$.offset").value(0))
                .andExpect(jsonPath("$.items[0].id").value(saved.path("id").asString()))
                .andExpect(jsonPath("$.items[0].answer").value("图像信息不足，无法确认切面。"))
                .andExpect(jsonPath("$.items[0].metrics.total_tokens").value(115));
        mvc.perform(authed(get("/api/v1/questions/" + saved.path("id").asString())))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.id").value(saved.path("id").asString()));
    }

    @Test
    void historyIsNewestFirstAndOffsetPaged() throws Exception {
        for (int index = 0; index < 55; index++) {
            repository.save(new QuestionRecord("record-" + index,
                    Instant.parse("2026-01-01T00:00:00Z").plusSeconds(index), STUDENT,
                    "{\"id\":\"record-" + index + "\"}"));
        }
        mvc.perform(authed(get("/api/v1/questions"))).andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(55))
                .andExpect(jsonPath("$.items.length()").value(20))
                .andExpect(jsonPath("$.items[0].id").value("record-54"))
                .andExpect(jsonPath("$.items[19].id").value("record-35"));
        mvc.perform(authed(get("/api/v1/questions").param("limit", "50").param("offset", "50")))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(5))
                .andExpect(jsonPath("$.items[0].id").value("record-4"))
                .andExpect(jsonPath("$.items[4].id").value("record-0"));
        mvc.perform(authed(get("/api/v1/questions").param("limit", "500"))).andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("invalid_request"));
        mvc.perform(authed(get("/api/v1/questions").param("offset", "-1"))).andExpect(status().isBadRequest());
    }

    @Test
    void historyIsPrivateToItsOwnerAndDeletable() throws Exception {
        repository.save(new QuestionRecord("mine", Instant.parse("2026-01-01T00:00:00Z"), STUDENT, "{\"id\":\"mine\"}"));
        repository.save(new QuestionRecord("theirs", Instant.parse("2026-01-01T00:00:00Z"), PEER, "{\"id\":\"theirs\"}"));
        mvc.perform(authed(get("/api/v1/questions"))).andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(1))
                .andExpect(jsonPath("$.items[0].id").value("mine"));
        mvc.perform(get("/api/v1/questions").header("Authorization", "Bearer " + peerToken))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(1))
                .andExpect(jsonPath("$.items[0].id").value("theirs"));
        mvc.perform(authed(get("/api/v1/questions/theirs")))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("not_found"));
        mvc.perform(authed(delete("/api/v1/questions/theirs"))).andExpect(status().isNotFound());
        assertThat(repository.count()).isEqualTo(2);
        mvc.perform(authed(delete("/api/v1/questions/mine"))).andExpect(status().isNoContent());
        mvc.perform(authed(get("/api/v1/questions/mine"))).andExpect(status().isNotFound());
        assertThat(repository.count()).isEqualTo(1);
    }

    @Test
    void everyBusinessRouteRequiresAValidBearerToken() throws Exception {
        mvc.perform(get("/api/v1/questions")).andExpect(status().isUnauthorized())
                .andExpect(header().string("WWW-Authenticate", org.hamcrest.Matchers.containsString("Bearer")))
                .andExpect(jsonPath("$.code").value("unauthorized"));
        mvc.perform(get("/api/v1/datasets")).andExpect(status().isUnauthorized());
        mvc.perform(get("/api/v1/experiments")).andExpect(status().isUnauthorized());
        mvc.perform(get("/api/v1/questions").header("Authorization", "Bearer not-a-token"))
                .andExpect(status().isUnauthorized());
        String tampered = token + "x";
        mvc.perform(get("/api/v1/questions").header("Authorization", "Bearer " + tampered))
                .andExpect(status().isUnauthorized());
        mvc.perform(get("/api/v1/questions").header("Authorization", "Basic abc"))
                .andExpect(status().isUnauthorized());
        mvc.perform(get("/api/v1/health")).andExpect(status().isOk());
    }

    @Test
    void tokenEndpointOnlyIssuesToStudentEducationMailboxes() throws Exception {
        mvc.perform(post("/api/v1/auth/token").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"email\":\"zhang@stu.pku.edu.cn\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.token").isNotEmpty())
                .andExpect(jsonPath("$.token_type").value("Bearer"))
                .andExpect(jsonPath("$.email").value("zhang@stu.pku.edu.cn"))
                .andExpect(jsonPath("$.policy").isNotEmpty())
                .andExpect(jsonPath("$.expires_at").isNotEmpty());
        for (String ineligible : new String[] {
                "{\"email\":\"zhang@pku.edu.cn\"}", "{\"email\":\"zhang@gmail.com\"}",
                "{\"email\":\"zhang@example.edu\"}", "{\"email\":\"zhang@marketing.edu.cn\"}"}) {
            mvc.perform(post("/api/v1/auth/token").contentType(MediaType.APPLICATION_JSON).content(ineligible))
                    .andExpect(status().isForbidden())
                    .andExpect(jsonPath("$.code").value("ineligible_email"));
        }
        for (String malformed : new String[] {"{}", "{\"email\":\"\"}", "{\"email\":\"nope\"}",
                "{\"email\":\"a@@stu.edu.cn\"}", "{\"email\":\"a b@stu.edu.cn\"}"}) {
            mvc.perform(post("/api/v1/auth/token").contentType(MediaType.APPLICATION_JSON).content(malformed))
                    .andExpect(status().isBadRequest())
                    .andExpect(jsonPath("$.code").value("invalid_request"));
        }
    }

    @Test
    void authMeAndPolicyDescribeThePublishedFlow() throws Exception {
        mvc.perform(authed(get("/api/v1/auth/me"))).andExpect(status().isOk())
                .andExpect(jsonPath("$.email").value(STUDENT))
                .andExpect(jsonPath("$.authenticated").value(true));
        mvc.perform(get("/api/v1/auth/policy")).andExpect(status().isOk())
                .andExpect(jsonPath("$.require_education_domain").value(true))
                .andExpect(jsonPath("$.student_label_prefixes[0]").value("stu"))
                .andExpect(jsonPath("$.token_ttl_days").value(30));
    }

    @Test
    void strategiesCatalogueIsPublished() throws Exception {
        mvc.perform(authed(get("/api/v1/strategies"))).andExpect(status().isOk())
                .andExpect(jsonPath("$.strategies.length()").value(4))
                .andExpect(jsonPath("$.strategies[0].id").value("direct_vqa"))
                .andExpect(jsonPath("$.strategies[3].id").value("tool_vqa"))
                .andExpect(jsonPath("$.strategies[3].requires_measurement_weights").value(true));
        assertThat(CALLS.get()).isZero();
    }

    @Test
    void providerNotConfiguredIs503AndDoesNotCreateHistory() throws Exception {
        reply(503, "{\"detail\":\"OpenAI-compatible provider is not configured\"}");
        mvc.perform(authed(multipart("/api/v1/questions").file(image()).param("question", "检查切面")))
                .andExpect(status().isServiceUnavailable())
                .andExpect(jsonPath("$.detail").value("OpenAI-compatible provider is not configured"))
                .andExpect(jsonPath("$.code").value("upstream_unavailable"))
                .andExpect(jsonPath("$.answer").doesNotExist());
        assertThat(repository.count()).isZero();
    }

    @Test
    void preservesUpstreamValidationStatus() throws Exception {
        reply(422, "{\"detail\":\"Image cannot be decoded\"}");
        mvc.perform(authed(multipart("/api/v1/questions").file(image()).param("question", "检查切面")))
                .andExpect(status().isUnprocessableContent())
                .andExpect(jsonPath("$.detail").value("Image cannot be decoded"));
        assertThat(repository.count()).isZero();
    }

    @Test
    void upstreamTimeoutReturns504WithoutHistory() throws Exception {
        REPLY.set(new StubReply(200, "application/json", ANSWER.getBytes(StandardCharsets.UTF_8), 1600));
        mvc.perform(authed(multipart("/api/v1/questions").file(image()).param("question", "检查切面")))
                .andExpect(status().isGatewayTimeout())
                .andExpect(jsonPath("$.detail").value("Pipeline is unavailable or timed out"))
                .andExpect(jsonPath("$.code").value("upstream_unavailable"));
        assertThat(repository.count()).isZero();
    }

    @Test
    void malformedSuccessAndSensitiveFailureDoNotLeakOrPersist() throws Exception {
        reply(200, "{\"answer\":\"incomplete\"}");
        mvc.perform(authed(multipart("/api/v1/questions").file(image()).param("question", "检查切面")))
                .andExpect(status().isBadGateway());
        reply(500, "{\"detail\":\"Authorization: Bearer sk-secret-value\"}");
        mvc.perform(authed(multipart("/api/v1/questions").file(image()).param("question", "检查切面")))
                .andExpect(status().isInternalServerError())
                .andExpect(jsonPath("$.detail").value("Pipeline request failed"));
        assertThat(repository.count()).isZero();
    }

    @Test
    void rejectsInvalidQuestionsAndImagesBeforeCallingPipeline() throws Exception {
        mvc.perform(authed(multipart("/api/v1/questions").file(image()).param("question", "  ")))
                .andExpect(status().isBadRequest());
        mvc.perform(authed(multipart("/api/v1/questions").file(image()).param("question", "x".repeat(2001))))
                .andExpect(status().isBadRequest());
        mvc.perform(authed(multipart("/api/v1/questions").file(image()).param("question", "Q")
                        .param("strategy", "unknown")))
                .andExpect(status().isBadRequest());
        mvc.perform(authed(multipart("/api/v1/questions").file(image("x.png", "image/png", new byte[0]))
                        .param("question", "Q"))).andExpect(status().isBadRequest());
        mvc.perform(authed(multipart("/api/v1/questions").file(image("x.svg", "image/svg+xml", PNG))
                        .param("question", "Q"))).andExpect(status().isUnsupportedMediaType());
        mvc.perform(authed(multipart("/api/v1/questions").file(image("x.png", "image/png", "not an image".getBytes()))
                        .param("question", "Q"))).andExpect(status().isUnsupportedMediaType());
        mvc.perform(authed(multipart("/api/v1/questions")
                        .file(image("x.png", "image/png", new byte[10 * 1024 * 1024 + 1])).param("question", "Q")))
                .andExpect(status().isContentTooLarge());
        mvc.perform(authed(multipart("/api/v1/questions").param("question", "Q")))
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
        mvc.perform(get("/api/v1/health")).andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("ok"))
                .andExpect(jsonPath("$.pipeline.provider_configured").value(false))
                .andExpect(jsonPath("$.pipeline.api_key").doesNotExist());
        reply(503, "{\"detail\":\"Service unavailable\"}");
        mvc.perform(get("/api/v1/health")).andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("degraded"))
                .andExpect(jsonPath("$.pipeline.status").value("unavailable"));
    }

    @Test
    void datasetProxiesCountsAndRecordsAndValidatesFilters() throws Exception {
        reply(200, "{\"sources\":[],\"summary\":{\"total\":0},\"manifest_version\":null,\"warnings\":[]}");
        mvc.perform(authed(get("/api/v1/datasets"))).andExpect(status().isOk())
                .andExpect(jsonPath("$.summary.total").value(0));
        assertThat(CAPTURE.get().path()).isEqualTo("/v1/datasets");
        reply(200, "{\"records\":[],\"total\":0}");
        mvc.perform(authed(get("/api/v1/datasets/records").param("split", "test")
                        .param("limit", "12").param("offset", "24")))
                .andExpect(status().isOk()).andExpect(jsonPath("$.total").value(0));
        assertThat(CAPTURE.get().query()).contains("limit=12").contains("offset=24").contains("split=test");
        int priorCalls = CALLS.get();
        mvc.perform(authed(get("/api/v1/datasets/records").param("limit", "1000")))
                .andExpect(status().isBadRequest());
        mvc.perform(authed(get("/api/v1/datasets/records").param("limit", "bad")))
                .andExpect(status().isBadRequest());
        mvc.perform(authed(get("/api/v1/datasets/records").param("split", "unknown")))
                .andExpect(status().isBadRequest());
        // 空串在 Python 层等于"不过滤"，但公开 API 必须先拒掉它 —— 两层语义不同，各自钉死。
        mvc.perform(authed(get("/api/v1/datasets/records").param("split", "")))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("invalid_request"));
        assertThat(CALLS.get()).isEqualTo(priorCalls);
    }

    @Test
    void imageProxyUsesEncodedRecordIdAndRejectsUnexpectedContent() throws Exception {
        REPLY.set(new StubReply(200, "image/png", PNG, 0));
        mvc.perform(authed(get("/api/v1/datasets/image").param("record_id", "a&path=/etc/passwd")))
                .andExpect(status().isOk()).andExpect(content().bytes(PNG))
                .andExpect(header().string("X-Content-Type-Options", "nosniff"));
        assertThat(CAPTURE.get().path()).isEqualTo("/v1/datasets/image");
        assertThat(CAPTURE.get().query()).doesNotContain("&path=");
        reply(200, "{\"detail\":\"not an image\"}");
        mvc.perform(authed(get("/api/v1/datasets/image").param("record_id", "record-1")))
                .andExpect(status().isBadGateway());
        reply(404, "{\"detail\":\"Record has no image\"}");
        mvc.perform(authed(get("/api/v1/datasets/image").param("record_id", "missing")))
                .andExpect(status().isNotFound()).andExpect(jsonPath("$.detail").value("Record has no image"));
    }

    @Test
    void experimentCreationAndSelectionProxyContract() throws Exception {
        reply(202, "{\"id\":\"run-1\",\"status\":\"queued\",\"split\":\"validation\"}");
        mvc.perform(authed(post("/api/v1/experiments").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"split\":\"validation\",\"strategies\":[\"direct_vqa\",\"rag_vqa\","
                                + "\"staged_agent\",\"tool_vqa\"],\"limit\":20}")))
                .andExpect(status().isAccepted()).andExpect(jsonPath("$.id").value("run-1"));
        assertThat(CAPTURE.get().path()).isEqualTo("/v1/experiments");
        reply(200, "{\"id\":\"run-1\",\"status\":\"completed\"}");
        mvc.perform(authed(get("/api/v1/experiments/run-1"))).andExpect(status().isOk());
        assertThat(CAPTURE.get().path()).isEqualTo("/v1/experiments/run-1");
        reply(200, "{\"selection_id\":\"selection-1\",\"strategy\":\"rag_vqa\"}");
        mvc.perform(authed(post("/api/v1/experiments/run-1/select").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"strategy\":\"rag_vqa\"}")))
                .andExpect(status().isOk()).andExpect(jsonPath("$.selection_id").value("selection-1"));
        assertThat(CAPTURE.get().path()).isEqualTo("/v1/experiments/run-1/select");
        reply(200, "[]");
        mvc.perform(authed(get("/api/v1/experiments"))).andExpect(status().isOk()).andExpect(content().json("[]"));
    }

    @Test
    void experimentsRejectInvalidRequestsAndRequireFrozenTestSelection() throws Exception {
        for (String invalid : new String[] {
                "{}", "{\"split\":\"train\",\"strategies\":[\"direct_vqa\"],\"limit\":1}",
                "{\"split\":\"validation\",\"strategies\":[\"direct_vqa\"],\"limit\":201}",
                "{\"split\":\"validation\",\"strategies\":[\"direct_vqa\",\"direct_vqa\"],\"limit\":1}",
                "{\"split\":\"validation\",\"strategies\":[\"unknown\"],\"limit\":1}",
                "{\"split\":\"validation\",\"strategies\":[\"direct_vqa\",\"rag_vqa\",\"staged_agent\","
                        + "\"tool_vqa\",\"direct_vqa\"],\"limit\":1}"
        }) {
            mvc.perform(authed(post("/api/v1/experiments").contentType(MediaType.APPLICATION_JSON).content(invalid)))
                    .andExpect(status().isBadRequest()).andExpect(jsonPath("$.detail").isString());
        }
        mvc.perform(authed(post("/api/v1/experiments").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"split\":\"test\",\"strategies\":[\"direct_vqa\"],\"limit\":1}")))
                .andExpect(status().isUnprocessableContent());
        assertThat(CALLS.get()).isZero();
        reply(409, "{\"detail\":\"Dataset changed after selection\"}");
        mvc.perform(authed(post("/api/v1/experiments").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"split\":\"test\",\"strategies\":[\"direct_vqa\"],\"limit\":1,"
                                + "\"selection_id\":\"selection-1\"}")))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.detail").value("Dataset changed after selection"));
    }

    @Test
    void oversizedJsonBodiesAndUnsupportedMethodsHaveConsistentErrors() throws Exception {
        mvc.perform(authed(post("/api/v1/experiments").contentType(MediaType.APPLICATION_JSON)
                        .content(" ".repeat(65537))))
                .andExpect(status().isContentTooLarge())
                .andExpect(jsonPath("$.detail").value("JSON body must be at most 64 KiB"))
                .andExpect(jsonPath("$.code").value("payload_too_large"));
        // The cap is not experiment-specific: an anonymous caller cannot make the service buffer a huge body either.
        mvc.perform(post("/api/v1/auth/token").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"email\":\"" + "a".repeat(65537) + "\"}"))
                .andExpect(status().isContentTooLarge())
                .andExpect(jsonPath("$.code").value("payload_too_large"));
        mvc.perform(authed(delete("/api/v1/questions"))).andExpect(status().isMethodNotAllowed())
                .andExpect(jsonPath("$.code").value("method_not_allowed"));
        mvc.perform(authed(get("/api/v1/nope"))).andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("not_found"));
        assertThat(CALLS.get()).isZero();
    }

    @Test
    void historyPagingReconstructsExactlyTheOwnersRecordsAcrossMailboxes() throws Exception {
        List<String> owners = List.of("s0@stu.puma.edu.cn", "s1@stu.puma.edu.cn", "s2@stu.puma.edu.cn",
                "s3@stu.puma.edu.cn", "s4@stu.puma.edu.cn", "s5@stu.puma.edu.cn");
        Map<String, Set<String>> expected = new LinkedHashMap<>();
        Instant base = Instant.parse("2026-02-01T00:00:00Z");
        for (int owner = 0; owner < owners.size(); owner++) {
            Set<String> ids = new LinkedHashSet<>();
            for (int index = 0; index < 7; index++) {
                String id = "s" + owner + "-" + index;
                repository.save(new QuestionRecord(id, base.plusSeconds(owner * 100L + index), owners.get(owner),
                        "{\"id\":\"" + id + "\",\"question\":\"q-" + id + "\"}"));
                ids.add(id);
            }
            expected.put(owners.get(owner), ids);
        }

        Random random = new Random(20260928L);
        for (String owner : owners) {
            String bearer = "Bearer " + tokens.issue(owner, Instant.now()).token();
            Set<String> walked = new LinkedHashSet<>();
            for (int round = 0; round < 5; round++) {
                int pageSize = 1 + random.nextInt(5);
                Set<String> page = new LinkedHashSet<>();
                int offset = 0;
                while (true) {
                    JsonNode body = mapper.readTree(mvc.perform(get("/api/v1/questions")
                                    .param("limit", String.valueOf(pageSize))
                                    .param("offset", String.valueOf(offset))
                                    .header("Authorization", bearer))
                            .andExpect(status().isOk())
                            .andReturn().getResponse().getContentAsString(StandardCharsets.UTF_8));
                    assertThat(body.path("total").asInt()).as("%s 的 total 与分页无关", owner).isEqualTo(7);
                    for (JsonNode item : body.path("items")) {
                        String id = item.path("id").asString();
                        assertThat(page.add(id)).as("%s 第 %d 轮出现重复 id %s", owner, round, id).isTrue();
                        assertThat(expected.get(owner)).as("%s 看到了他人的记录 %s", owner, id).contains(id);
                    }
                    if (body.path("items").size() < pageSize) {
                        break;
                    }
                    offset += pageSize;
                }
                walked.addAll(page);
            }
            assertThat(walked).as("%s 的分页遍历必须精确重建本人 7 条记录", owner)
                    .containsExactlyInAnyOrderElementsOf(expected.get(owner));
        }
    }

    @Test
    void historyPagingBoundsMatchTheDocumentedLimits() throws Exception {
        mvc.perform(authed(get("/api/v1/questions").param("offset", "100000"))).andExpect(status().isOk());
        mvc.perform(authed(get("/api/v1/questions").param("offset", "100001")))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("invalid_request"));
        mvc.perform(authed(get("/api/v1/questions").param("limit", "100"))).andExpect(status().isOk());
        mvc.perform(authed(get("/api/v1/questions").param("limit", "101"))).andExpect(status().isBadRequest());
        mvc.perform(authed(get("/api/v1/questions").param("limit", "0"))).andExpect(status().isBadRequest());
    }

    @Test
    void aForeignRecordCannotBeReadOrDeletedAndItsContentNeverLeaks() throws Exception {
        String marker = "SECRET-MARKER-A-877";
        repository.save(new QuestionRecord("secret-a", Instant.parse("2026-01-01T00:00:00Z"), STUDENT,
                "{\"id\":\"secret-a\",\"question\":\"" + marker + "\"}"));
        String peer = "Bearer " + peerToken;

        String readBody = mvc.perform(get("/api/v1/questions/secret-a").header("Authorization", peer))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("not_found"))
                .andReturn().getResponse().getContentAsString(StandardCharsets.UTF_8);
        String deleteBody = mvc.perform(delete("/api/v1/questions/secret-a").header("Authorization", peer))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("not_found"))
                .andReturn().getResponse().getContentAsString(StandardCharsets.UTF_8);
        assertThat(readBody).as("越权读的 404 不得泄漏他人记录内容").doesNotContain(marker);
        assertThat(deleteBody).as("越权删的 404 不得泄漏他人记录内容").doesNotContain(marker);
        assertThat(repository.count()).as("越权删除不得生效").isEqualTo(1);

        mvc.perform(authed(get("/api/v1/questions/secret-a")))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.question").value(marker));
    }

    private MockHttpServletRequestBuilder authed(MockHttpServletRequestBuilder request) {
        return request.header("Authorization", "Bearer " + token);
    }

    private MockMultipartHttpServletRequestBuilder authed(MockMultipartHttpServletRequestBuilder request) {
        return request.header("Authorization", "Bearer " + token);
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
                    exchange.getRequestURI().getRawQuery(),
                    new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8)));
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
