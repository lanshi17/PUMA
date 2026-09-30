package org.puma.sdk.model;

/** Answer of {@code GET /api/v1/auth/me}. */
public record Me(String email, Boolean authenticated, String policy) {
    public boolean isAuthenticated() {
        return Boolean.TRUE.equals(authenticated);
    }
}
