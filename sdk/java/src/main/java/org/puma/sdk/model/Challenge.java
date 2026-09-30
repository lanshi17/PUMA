package org.puma.sdk.model;

import java.time.Instant;

/**
 * Answer of {@code POST /api/v1/auth/challenge}: a one-time code was delivered to the mailbox.
 *
 * <p>The code itself is never in the response - it arrives by mail, which is the whole point.
 */
public record Challenge(String email, String expiresAt, String delivery) {
    public Instant expiresAtInstant() {
        return expiresAt == null ? null : Instant.parse(expiresAt);
    }
}
