package org.puma.sdk.model;

import java.time.Instant;
import java.time.format.DateTimeParseException;

/** Answer of {@code POST /api/v1/auth/token}. */
public record TokenResponse(String email, String token, String tokenType, String expiresAt, String policy) {

    public Instant expiresAtInstant() {
        try {
            return expiresAt == null ? null : Instant.parse(expiresAt);
        } catch (DateTimeParseException exception) {
            return null;
        }
    }

    public boolean isExpired(Instant now) {
        Instant expiry = expiresAtInstant();
        return expiry == null || !expiry.isAfter(now);
    }
}
