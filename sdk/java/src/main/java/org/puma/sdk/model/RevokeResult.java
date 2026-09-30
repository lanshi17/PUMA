package org.puma.sdk.model;

/** Answer of {@code POST /api/v1/auth/revoke}: how many tokens died, and for which scope. */
public record RevokeResult(Integer revoked, String scope) {
    public int count() {
        return revoked == null ? 0 : revoked;
    }
}
