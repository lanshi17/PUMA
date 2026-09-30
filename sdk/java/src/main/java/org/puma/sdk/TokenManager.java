package org.puma.sdk;

import java.time.Duration;
import java.time.Instant;
import java.util.Map;
import java.util.function.Supplier;
import org.puma.sdk.model.TokenResponse;
import tools.jackson.databind.JsonNode;

/**
 * Exchanges a student mailbox for a bearer token and keeps it fresh. The token is fetched lazily on
 * first use and renewed one minute before it expires, so a long-running client never fails on an
 * expiry it could have foreseen. A rejected token is discarded and re-fetched once by the transport.
 */
final class TokenManager implements Supplier<String> {
    private static final Duration EXPIRY_SKEW = Duration.ofMinutes(1);
    private static final Duration UNPARSEABLE_TTL = Duration.ofMinutes(5);

    private final HttpTransport transport;
    private final String email;
    /** One-time mailbox-ownership code, when the deployment runs with ownership.mode=code. */
    private final Supplier<String> accessCode;
    private volatile Cached cached;

    private record Cached(String token, Instant refreshAfter) {
        boolean usable(Instant now) {
            return token != null && !token.isBlank() && refreshAfter != null && refreshAfter.isAfter(now);
        }
    }

    TokenManager(HttpTransport transport, String email) {
        this(transport, email, null);
    }

    TokenManager(HttpTransport transport, String email, Supplier<String> accessCode) {
        this.transport = transport;
        this.email = email;
        this.accessCode = accessCode;
    }

    @Override
    public String get() {
        return token();
    }

    /** Current token, fetching or renewing it when needed. */
    String token() {
        Cached current = cached;
        if (current != null && current.usable(Instant.now())) {
            return current.token();
        }
        synchronized (this) {
            current = cached;
            if (current != null && current.usable(Instant.now())) {
                return current.token();
            }
            cached = fetch(Instant.now());
            return cached.token();
        }
    }

    void invalidate() {
        cached = null;
    }

    private Cached fetch(Instant now) {
        Map<String, Object> body = new java.util.LinkedHashMap<>();
        body.put("email", email);
        String code = accessCode == null ? null : accessCode.get();
        if (code != null && !code.isBlank()) {
            body.put("code", code);
        }
        JsonNode response = transport.postJson("/api/v1/auth/token", body);
        if (response == null || !response.path("token").isTextual()) {
            throw new PumaTransportException("The PUMA backend did not return a token for " + email);
        }
        TokenResponse issued = transport.mapper().treeToValue(response, TokenResponse.class);
        Instant expiresAt = issued == null ? null : issued.expiresAtInstant();
        Instant refreshAfter = expiresAt == null ? now.plus(UNPARSEABLE_TTL) : expiresAt.minus(EXPIRY_SKEW);
        if (!refreshAfter.isAfter(now)) {
            refreshAfter = now.plus(UNPARSEABLE_TTL);
        }
        return new Cached(response.path("token").asString(), refreshAfter);
    }
}
