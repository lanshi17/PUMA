package org.puma.auth;

import jakarta.servlet.http.HttpServletRequest;
import java.time.Instant;

/**
 * Identity of the caller behind an authenticated request.
 *
 * <p>The mailbox identifies the caller; {@code jti} and {@code expiresAt} describe the <em>token</em>
 * that proved it, which is what revocation needs (a caller may only revoke its own token). No request
 * payload derived from either value is stored anywhere.
 */
public record Caller(String email, String jti) {
    public static final String ATTRIBUTE = "puma.caller.email";
    public static final String JTI_ATTRIBUTE = "puma.caller.jti";
    public static final String EXPIRES_ATTRIBUTE = "puma.caller.expires";
    /** Identity used when authentication is disabled and no token was presented. */
    public static final String ANONYMOUS = "anonymous@local";

    public static Caller of(HttpServletRequest request) {
        Object value = request.getAttribute(ATTRIBUTE);
        Object jti = request.getAttribute(JTI_ATTRIBUTE);
        return new Caller(
                value instanceof String email && !email.isBlank() ? email : ANONYMOUS,
                jti instanceof String id ? id : "");
    }

    /** Instant the presented token expires, or {@code null} when the request was anonymous. */
    public static Instant expiresAt(HttpServletRequest request) {
        Object value = request.getAttribute(EXPIRES_ATTRIBUTE);
        return value instanceof Instant instant ? instant : null;
    }

    public boolean authenticated() {
        return !ANONYMOUS.equals(email);
    }
}
