package org.puma.sdk;

import java.io.IOException;
import java.net.URI;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import org.puma.sdk.model.Answer;
import org.puma.sdk.model.AuthPolicy;
import org.puma.sdk.model.Challenge;
import org.puma.sdk.model.DatasetSummary;
import org.puma.sdk.model.Experiment;
import org.puma.sdk.model.ExperimentRequest;
import org.puma.sdk.model.Health;
import org.puma.sdk.model.Me;
import org.puma.sdk.model.QuestionPage;
import org.puma.sdk.model.RecordPage;
import org.puma.sdk.model.RevokeResult;
import org.puma.sdk.model.Selection;
import org.puma.sdk.model.SelectionRequest;
import org.puma.sdk.model.StrategyInfo;
import org.puma.sdk.model.TokenResponse;
import tools.jackson.core.type.TypeReference;
import tools.jackson.databind.DeserializationFeature;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;
import tools.jackson.databind.PropertyNamingStrategies;
import tools.jackson.databind.json.JsonMapper;

/**
 * Client for the PUMA backend API (see {@code docs/openapi/puma-v1.json}).
 *
 * <pre>{@code
 * try (PumaClient puma = PumaClient.builder()
 *         .baseUrl("http://127.0.0.1:8080")
 *         .email("zhang@stu.pku.edu.cn")
 *         .build()) {
 *     Answer answer = puma.ask(Path.of("scan.png"), "这是胎儿的哪个切面？");
 * }
 * }</pre>
 *
 * <p>Instances are thread-safe, hold a small connection pool and should be reused. Provide either an
 * {@code email} (the SDK obtains and renews the bearer token itself) or a pre-issued {@code token};
 * with neither, the client calls an unauthenticated deployment, which only works when the service
 * runs with {@code PUMA_AUTH_REQUIRED=false}.
 */
public final class PumaClient implements AutoCloseable {
    /** Longest side accepted by the pipeline is 1600 px; uploads are capped at 10 MiB. */
    public static final long MAX_IMAGE_BYTES = 10L * 1024 * 1024;
    public static final int MAX_QUESTION_LENGTH = 2000;
    public static final int MAX_PAGE_SIZE = 100;
    /** The service rejects deeper offsets; the SDK fails fast on the same bound instead of round-tripping. */
    public static final int MAX_OFFSET = 100_000;

    private static final TypeReference<List<Experiment>> EXPERIMENT_LIST = new TypeReference<>() {};
    private static final TypeReference<List<StrategyInfo>> STRATEGY_LIST = new TypeReference<>() {};

    private final HttpTransport transport;
    private final ObjectMapper mapper;
    private final Duration pollInterval;
    private final TokenManager tokens;
    private final java.util.concurrent.atomic.AtomicReference<String> accessCode;

    private PumaClient(Builder builder) {
        this.mapper = JsonMapper.builder()
                .propertyNamingStrategy(PropertyNamingStrategies.SNAKE_CASE)
                .disable(DeserializationFeature.FAIL_ON_UNKNOWN_PROPERTIES)
                .build();
        this.transport = new HttpTransport(builder.baseUrl, mapper, builder.requestTimeout, builder.maxAttempts);
        this.accessCode = new java.util.concurrent.atomic.AtomicReference<>(builder.accessCode);
        if (builder.token != null && !builder.token.isBlank()) {
            String fixed = builder.token;
            this.tokens = null;
            transport.useToken(() -> fixed, null);
        } else if (builder.email != null && !builder.email.isBlank()) {
            TokenManager manager = new TokenManager(transport, builder.email, accessCode::get);
            this.tokens = manager;
            transport.useToken(manager, manager::invalidate);
        } else {
            this.tokens = null;
        }
        this.pollInterval = builder.pollInterval;
    }

    public static Builder builder() {
        return new Builder();
    }

    // ------------------------------------------------------------------ service

    /** Service and pipeline status; never throws for a degraded pipeline. */
    public Health health() {
        return read(transport.getJson("/api/v1/health", Map.of()), Health.class);
    }

    /** The strategies this backend offers, including which ones need trained measurement weights. */
    public List<StrategyInfo> strategies() {
        JsonNode node = transport.getJson("/api/v1/strategies", Map.of());
        return convert(node == null ? null : node.path("strategies"), STRATEGY_LIST, List.of());
    }

    // --------------------------------------------------------------------- auth

    /** Requests a token for an eligible student mailbox. The caller does not need a token already. */
    public TokenResponse createToken(String email) {
        if (email == null || email.isBlank()) {
            throw new IllegalArgumentException("An email address is required");
        }
        return read(transport.postJson("/api/v1/auth/token", Map.of("email", email)), TokenResponse.class);
    }

    /**
     * Requests a token with the one-time code that was mailed to the mailbox
     * ({@code puma.auth.ownership.mode=code}). The caller does not need a token already.
     */
    public TokenResponse createToken(String email, String code) {
        if (email == null || email.isBlank()) {
            throw new IllegalArgumentException("An email address is required");
        }
        java.util.Map<String, Object> body = new java.util.LinkedHashMap<>();
        body.put("email", email);
        if (code != null && !code.isBlank()) {
            body.put("code", code);
        }
        return read(transport.postJson("/api/v1/auth/token", body), TokenResponse.class);
    }

    /**
     * Asks the backend to mail a one-time ownership code for {@code email}.
     *
     * <p>Sent anonymously on purpose: this is the call a caller makes when it has no usable token.
     * Only meaningful when the deployment runs with ownership verification turned on; otherwise the
     * backend answers 400 and this method throws {@link PumaApiException}.
     */
    public Challenge challenge(String email) {
        if (email == null || email.isBlank()) {
            throw new IllegalArgumentException("An email address is required");
        }
        return read(transport.postJson("/api/v1/auth/challenge", java.util.Map.of("email", email)), Challenge.class);
    }

    /** Revokes the token currently in use, so a leaked copy stops working immediately. */
    public RevokeResult revoke() {
        return revoke("token");
    }

    /**
     * Revokes tokens on the server.
     *
     * @param scope {@code token} (only the presented one) or {@code mailbox} (every outstanding token
     *              of this mailbox). Identity is taken from the token, never from the caller's input.
     */
    public RevokeResult revoke(String scope) {
        String effective = scope == null || scope.isBlank() ? "token" : scope.trim();
        if (!"token".equals(effective) && !"mailbox".equals(effective)) {
            throw new IllegalArgumentException("scope must be 'token' or 'mailbox'");
        }
        RevokeResult result = read(
                transport.postJson("/api/v1/auth/revoke", java.util.Map.of("scope", effective)), RevokeResult.class);
        if (tokens != null) {
            // Drop the cached token: keeping it would only produce a 401 on the next call.
            tokens.invalidate();
        }
        if ("mailbox".equals(effective)) {
            // Every token of the mailbox is gone, and the code that obtained it was single-use, so the
            // caller must start a fresh challenge (documented in docs/sdk-java.md).
            accessCode.set(null);
        }
        return result;
    }

    /** Identity behind the token in use. */
    public Me me() {
        return read(transport.getJson("/api/v1/auth/me", Map.of()), Me.class);
    }

    /** The mailbox rule this deployment enforces, so clients can explain it to their users. */
    public AuthPolicy authPolicy() {
        return read(transport.getJson("/api/v1/auth/policy", Map.of()), AuthPolicy.class);
    }

    // ---------------------------------------------------------------- questions

    /** Asks about an image with the default {@link Strategy#STAGED_AGENT} strategy. */
    public Answer ask(Path image, String question) {
        return ask(image, question, Strategy.STAGED_AGENT);
    }

    public Answer ask(Path image, String question, Strategy strategy) {
        if (image == null) {
            throw new IllegalArgumentException("An image path is required");
        }
        byte[] bytes;
        try {
            bytes = Files.readAllBytes(image);
        } catch (IOException exception) {
            throw new IllegalArgumentException("Image could not be read: " + image, exception);
        }
        Path name = image.getFileName();
        return ask(bytes, name == null ? "image" : name.toString(), question, strategy);
    }

    /** Asks about in-memory image bytes; the file name only picks the multipart content type. */
    public Answer ask(byte[] image, String filename, String question, Strategy strategy) {
        validate(image, question, strategy);
        String name = filename == null || filename.isBlank() ? "image.png" : filename;
        Map<String, String> fields = new LinkedHashMap<>();
        fields.put("question", question.strip());
        fields.put("strategy", strategy.wire());
        return read(transport.postMultipart("/api/v1/questions", fields, name, mimeFor(name), image), Answer.class);
    }

    /** One page of the caller's own history, newest first. */
    public QuestionPage history() {
        return history(20, 0);
    }

    public QuestionPage history(int limit, int offset) {
        checkPaging(limit, offset);
        return read(transport.getJson("/api/v1/questions", paging(limit, offset)), QuestionPage.class);
    }

    public Answer question(String id) {
        return read(transport.getJson("/api/v1/questions/" + checkedId(id), Map.of()), Answer.class);
    }

    /** Deletes one of the caller's own records. */
    public void deleteQuestion(String id) {
        transport.delete("/api/v1/questions/" + checkedId(id));
    }

    // ------------------------------------------------------------------ datasets

    public DatasetSummary datasets() {
        return read(transport.getJson("/api/v1/datasets", Map.of()), DatasetSummary.class);
    }

    public RecordPage records() {
        return records(null, 20, 0);
    }

    public RecordPage records(Split split, int limit, int offset) {
        if (limit < 1 || limit > 200 || offset < 0 || offset > MAX_OFFSET) {
            throw new IllegalArgumentException(
                    "limit must be 1 to 200 and offset must be 0 to " + MAX_OFFSET);
        }
        Map<String, String> query = new LinkedHashMap<>();
        query.put("limit", Integer.toString(limit));
        query.put("offset", Integer.toString(offset));
        if (split != null) {
            query.put("split", split.wire());
        }
        return read(transport.getJson("/api/v1/datasets/records", query), RecordPage.class);
    }

    /** Image bytes of a prepared record; only a record id is ever sent, never a path. */
    public byte[] datasetImage(String recordId) {
        if (recordId == null || recordId.isBlank()) {
            throw new IllegalArgumentException("A record id is required");
        }
        return transport.getBytes("/api/v1/datasets/image", Map.of("record_id", recordId));
    }

    // --------------------------------------------------------------- experiments

    public List<Experiment> experiments() {
        return convert(transport.getJson("/api/v1/experiments", Map.of()), EXPERIMENT_LIST, List.of());
    }

    /** Queues a validation comparison or a locked final test; returns the queued run. */
    public Experiment startExperiment(ExperimentRequest request) {
        if (request == null) {
            throw new IllegalArgumentException("An experiment request is required");
        }
        return read(transport.postJson("/api/v1/experiments", request), Experiment.class);
    }

    public Experiment experiment(String id) {
        return read(transport.getJson("/api/v1/experiments/" + checkedId(id), Map.of()), Experiment.class);
    }

    /** Polls until the run reaches a terminal status, or fails once the timeout elapses. */
    public Experiment awaitExperiment(String id, Duration timeout) {
        return awaitExperiment(id, timeout, pollInterval);
    }

    public Experiment awaitExperiment(String id, Duration timeout, Duration interval) {
        if (timeout == null || timeout.isNegative() || timeout.isZero()) {
            throw new IllegalArgumentException("A positive timeout is required");
        }
        Instant deadline = Instant.now().plus(timeout);
        Experiment run = experiment(id);
        while (!run.isTerminal()) {
            if (Instant.now().isAfter(deadline)) {
                throw new PumaTransportException(
                        "Experiment " + id + " was still " + run.status() + " after " + timeout);
            }
            try {
                Thread.sleep(Math.max(1, interval.toMillis()));
            } catch (InterruptedException exception) {
                Thread.currentThread().interrupt();
                throw new PumaTransportException("Interrupted while awaiting experiment " + id, exception);
            }
            run = experiment(id);
        }
        return run;
    }

    /** Locks the validation winner, which a final test run then requires as {@code selection_id}. */
    public Selection select(String experimentId, Strategy strategy) {
        if (strategy == null) {
            throw new IllegalArgumentException("A strategy is required");
        }
        return read(transport.postJson("/api/v1/experiments/" + checkedId(experimentId) + "/select",
                new SelectionRequest(strategy)), Selection.class);
    }

    @Override
    public void close() {
        transport.close();
    }

    // -------------------------------------------------------------------- plumbing

    private static void validate(byte[] image, String question, Strategy strategy) {
        if (question == null || question.isBlank() || question.strip().length() > MAX_QUESTION_LENGTH) {
            throw new IllegalArgumentException("Question must contain 1 to " + MAX_QUESTION_LENGTH + " characters");
        }
        if (strategy == null) {
            throw new IllegalArgumentException("A strategy is required");
        }
        if (image == null || image.length == 0) {
            throw new IllegalArgumentException("Image bytes are required");
        }
        if (image.length > MAX_IMAGE_BYTES) {
            throw new IllegalArgumentException("Image must be at most 10 MiB");
        }
    }

    private static void checkPaging(int limit, int offset) {
        if (limit < 1 || limit > MAX_PAGE_SIZE || offset < 0 || offset > MAX_OFFSET) {
            throw new IllegalArgumentException("limit must be 1 to " + MAX_PAGE_SIZE
                    + " and offset must be 0 to " + MAX_OFFSET);
        }
    }

    /** Insertion-ordered so the emitted query string is stable and easy to assert in logs. */
    private static Map<String, String> paging(int limit, int offset) {
        Map<String, String> query = new LinkedHashMap<>();
        query.put("limit", Integer.toString(limit));
        query.put("offset", Integer.toString(offset));
        return query;
    }

    private static String checkedId(String id) {
        if (id == null || !id.matches("[A-Za-z0-9_-]{1,100}")) {
            throw new IllegalArgumentException("Invalid id: " + id);
        }
        return id;
    }

    private static String mimeFor(String filename) {
        String lower = filename.toLowerCase(Locale.ROOT);
        if (lower.endsWith(".jpg") || lower.endsWith(".jpeg")) {
            return "image/jpeg";
        }
        if (lower.endsWith(".webp")) {
            return "image/webp";
        }
        return "image/png";
    }

    private <T> T read(JsonNode node, Class<T> type) {
        if (node == null || node.isNull()) {
            throw new PumaTransportException("The PUMA backend returned an empty response");
        }
        try {
            return mapper.treeToValue(node, type);
        } catch (RuntimeException exception) {
            throw new PumaTransportException(
                    "The PUMA backend returned a response that does not match the documented schema", exception);
        }
    }

    private <T> T convert(JsonNode node, TypeReference<T> type, T fallback) {
        if (node == null || node.isNull() || node.isMissingNode()) {
            return fallback;
        }
        try {
            return mapper.convertValue(node, type);
        } catch (RuntimeException exception) {
            throw new PumaTransportException(
                    "The PUMA backend returned a response that does not match the documented schema", exception);
        }
    }

    /** Fluent configuration. */
    public static final class Builder {
        private URI baseUrl = URI.create("http://127.0.0.1:8080");
        private String email;
        private String token;
        private String accessCode;
        private Duration requestTimeout = Duration.ofMinutes(5);
        private Duration pollInterval = Duration.ofMillis(500);
        private int maxAttempts = 2;

        /** Backend root, for example {@code http://127.0.0.1:8080}. */
        public Builder baseUrl(String url) {
            return baseUrl(URI.create(url));
        }

        public Builder baseUrl(URI url) {
            if (url == null || url.getHost() == null
                    || !("http".equals(url.getScheme()) || "https".equals(url.getScheme()))
                    || url.getUserInfo() != null || url.getQuery() != null || url.getFragment() != null) {
                throw new IllegalArgumentException("baseUrl must be an HTTP(S) URL without credentials, query or fragment");
            }
            String normalized = url.toString().replaceAll("/+$", "");
            this.baseUrl = URI.create(normalized);
            return this;
        }

        /** Student mailbox used to obtain and renew the bearer token automatically. */
        public Builder email(String email) {
            this.email = email;
            return this;
        }

        /** Pre-issued bearer token; takes precedence over {@link #email(String)}. */
        /**
         * One-time mailbox-ownership code, for deployments running with ownership verification. It is
         * used when the SDK fetches or renews a token, and forgotten after {@code revoke("mailbox")}.
         */
        public Builder accessCode(String code) {
            this.accessCode = code;
            return this;
        }

        public Builder token(String token) {
            this.token = token;
            return this;
        }

        /** Per-request timeout; questions can legitimately take minutes. */
        public Builder requestTimeout(Duration requestTimeout) {
            if (requestTimeout == null || requestTimeout.isNegative() || requestTimeout.isZero()) {
                throw new IllegalArgumentException("requestTimeout must be positive");
            }
            this.requestTimeout = requestTimeout;
            return this;
        }

        /** Attempts per request, including the first. 1 disables retries. */
        public Builder maxAttempts(int maxAttempts) {
            if (maxAttempts < 1) {
                throw new IllegalArgumentException("maxAttempts must be at least 1");
            }
            this.maxAttempts = maxAttempts;
            return this;
        }

        /** Poll interval used by {@link PumaClient#awaitExperiment(String, Duration)}. */
        public Builder pollInterval(Duration pollInterval) {
            if (pollInterval == null || pollInterval.isNegative() || pollInterval.isZero()) {
                throw new IllegalArgumentException("pollInterval must be positive");
            }
            this.pollInterval = pollInterval;
            return this;
        }

        public PumaClient build() {
            return new PumaClient(this);
        }
    }
}
