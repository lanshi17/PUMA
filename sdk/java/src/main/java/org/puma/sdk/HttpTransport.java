package org.puma.sdk;

import java.io.IOException;
import java.net.ConnectException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpConnectTimeoutException;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.function.Supplier;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

/**
 * HTTP plumbing: bearer injection, bounded retries, error mapping and multipart uploads.
 *
 * <p>GET and DELETE are retried on connection failures, 429 and 5xx. POST is retried only when the
 * request provably never reached the server (connect failure), because repeating a submitted
 * question would create a second history record - and a 429 does not prove the server did not
 * process the body before throttling it (independent-verifier finding D6). A throttled POST is
 * reported to the caller as a transient {@link PumaApiException} so the caller can decide.
 */
final class HttpTransport implements AutoCloseable {
    private static final Duration CONNECT_TIMEOUT = Duration.ofSeconds(10);
    private static final Duration MAX_BACKOFF = Duration.ofSeconds(2);
    private static final String TOKEN_PATH = "/api/v1/auth/token";

    /**
     * Paths that must never carry a token. {@code /auth/token} because fetching a token would
     * recurse, {@code /auth/challenge} because its whole purpose is "I have no usable token yet" -
     * and the server verifies any token that *is* presented, even on anonymous routes.
     */
    private static final Set<String> ANONYMOUS_PATHS = Set.of(TOKEN_PATH, "/api/v1/auth/challenge");

    private final HttpClient client;
    private final URI baseUri;
    private final ObjectMapper mapper;
    private final Duration requestTimeout;
    private final int maxAttempts;

    /** Set after construction: the token manager itself needs an unauthenticated transport. */
    private volatile Supplier<String> tokenSupplier;
    private volatile Runnable tokenInvalidator;

    HttpTransport(URI baseUri, ObjectMapper mapper, Duration requestTimeout, int maxAttempts) {
        this.client = HttpClient.newBuilder()
                .connectTimeout(CONNECT_TIMEOUT)
                .followRedirects(HttpClient.Redirect.NEVER)
                .version(HttpClient.Version.HTTP_1_1)
                .build();
        this.baseUri = baseUri;
        this.mapper = mapper;
        this.requestTimeout = requestTimeout;
        this.maxAttempts = Math.max(1, maxAttempts);
    }

    void useToken(Supplier<String> supplier, Runnable invalidator) {
        this.tokenSupplier = supplier;
        this.tokenInvalidator = invalidator;
    }

    ObjectMapper mapper() {
        return mapper;
    }

    JsonNode getJson(String path, Map<String, String> query) {
        return parseJson(execute("GET", path, query, null, null, true));
    }

    byte[] getBytes(String path, Map<String, String> query) {
        return execute("GET", path, query, null, null, true);
    }

    JsonNode postJson(String path, Object body) {        byte[] payload;
        try {
            payload = mapper.writeValueAsBytes(body);
        } catch (RuntimeException exception) {
            throw new PumaTransportException("Unable to encode the request body", exception);
        }
        return parseJson(execute("POST", path, Map.of(), payload, "application/json", false));
    }

    JsonNode postMultipart(String path, Map<String, String> fields, String filename, String mime, byte[] file) {
        MultipartBody body = MultipartBody.of("puma-" + UUID.randomUUID(), fields, "image", filename, mime, file);
        return parseJson(execute("POST", path, Map.of(), body.bytes(), body.contentType(), false));
    }

    /** DELETE is idempotent, so it may be repeated after a connection failure. */
    void delete(String path) {
        execute("DELETE", path, Map.of(), null, null, true);
    }

    private byte[] execute(String method, String path, Map<String, String> query, byte[] body, String contentType,
            boolean idempotent) {
        URI uri = uri(path, query);
        // The token endpoint itself must never be authenticated, or fetching a token would recurse.
        boolean anonymous = ANONYMOUS_PATHS.contains(path);
        PumaTransportException lastFailure = null;
        for (int attempt = 1; attempt <= maxAttempts; attempt++) {
            HttpRequest.Builder builder = HttpRequest.newBuilder(uri).timeout(requestTimeout);
            if (contentType != null) {
                builder.header("Content-Type", contentType);
            }
            builder.header("Accept", "application/json");
            Supplier<String> supplier = anonymous ? null : tokenSupplier;
            if (supplier != null) {
                String token = supplier.get();
                if (token != null && !token.isBlank()) {
                    builder.header("Authorization", "Bearer " + token);
                }
            }
            builder.method(method, body == null ? HttpRequest.BodyPublishers.noBody()
                    : HttpRequest.BodyPublishers.ofByteArray(body));
            try {
                HttpResponse<byte[]> response = client.send(builder.build(), HttpResponse.BodyHandlers.ofByteArray());
                int status = response.statusCode();
                if (status < 400) {
                    return response.body();
                }
                if (status == 401 && attempt == 1 && !anonymous && tokenInvalidator != null) {
                    // The cached token was rejected (expired, rotated policy); re-authenticate once.
                    tokenInvalidator.run();
                    continue;
                }
                boolean retryable = idempotent && (status == 429 || status >= 500);
                if (retryable && attempt < maxAttempts) {
                    sleep(backoff(attempt, response));
                    continue;
                }
                throw apiError(status, response.body());
            } catch (IOException exception) {
                // A connect failure means the request never reached the service and is safe to repeat.
                lastFailure = new PumaTransportException(
                        "Could not reach the PUMA backend at " + baseUri + " (" + exception.getMessage() + ")",
                        exception);
                boolean safeToRepeat = idempotent || exception instanceof ConnectException
                        || exception instanceof HttpConnectTimeoutException;
                if (!safeToRepeat || attempt == maxAttempts) {
                    throw lastFailure;
                }
                sleep(backoff(attempt, null));
            } catch (InterruptedException exception) {
                Thread.currentThread().interrupt();
                throw new PumaTransportException("PUMA request was interrupted", exception);
            }
        }
        throw lastFailure == null ? new PumaTransportException("PUMA request failed") : lastFailure;
    }

    private JsonNode parseJson(byte[] body) {
        if (body == null || body.length == 0) {
            return null;
        }
        try {
            return mapper.readTree(body);
        } catch (RuntimeException exception) {
            throw new PumaTransportException("The PUMA backend returned a body that is not JSON", exception);
        }
    }

    private PumaApiException apiError(int status, byte[] body) {
        String detail = null;
        String code = null;
        JsonNode parsed = null;
        try {
            parsed = body == null || body.length == 0 ? null : mapper.readTree(body);
        } catch (RuntimeException ignored) {
            // Fall through to the generic message below.
        }
        if (parsed != null && parsed.isObject()) {
            detail = parsed.path("detail").asString(null);
            code = parsed.path("code").asString(null);
        }
        if (detail == null || detail.isBlank()) {
            detail = new String(body == null ? new byte[0] : body, StandardCharsets.UTF_8);
        }
        if (detail == null || detail.isBlank() || detail.length() > 500 || detail.indexOf('\n') >= 0) {
            detail = "PUMA request failed with HTTP " + status;
        }
        return new PumaApiException(status, code, detail);
    }

    private URI uri(String path, Map<String, String> query) {
        StringBuilder url = new StringBuilder(baseUri.toString()).append(path);
        if (query != null && !query.isEmpty()) {
            Map<String, String> ordered = new LinkedHashMap<>(query);
            url.append('?');
            boolean first = true;
            for (Map.Entry<String, String> entry : ordered.entrySet()) {
                if (entry.getValue() == null) {
                    continue;
                }
                if (!first) {
                    url.append('&');
                }
                url.append(encode(entry.getKey())).append('=').append(encode(entry.getValue()));
                first = false;
            }
            if (first) {
                url.setLength(url.length() - 1);
            }
        }
        return URI.create(url.toString());
    }

    private static String encode(String value) {
        return java.net.URLEncoder.encode(value, StandardCharsets.UTF_8);
    }

    private static Duration backoff(int attempt, HttpResponse<?> response) {
        if (response != null) {
            String retryAfter = response.headers().firstValue("Retry-After").orElse(null);
            if (retryAfter != null) {
                try {
                    long seconds = Long.parseLong(retryAfter.trim());
                    if (seconds >= 0 && seconds <= 5) {
                        return Duration.ofSeconds(seconds);
                    }
                } catch (NumberFormatException ignored) {
                    // Fall back to exponential backoff.
                }
            }
        }
        Duration delay = Duration.ofMillis(250L * (1L << Math.min(attempt - 1, 3)));
        return delay.compareTo(MAX_BACKOFF) > 0 ? MAX_BACKOFF : delay;
    }

    private static void sleep(Duration duration) {
        try {
            Thread.sleep(duration.toMillis());
        } catch (InterruptedException exception) {
            Thread.currentThread().interrupt();
            throw new PumaTransportException("PUMA request was interrupted", exception);
        }
    }

    @Override
    public void close() {
        client.close();
    }
}
