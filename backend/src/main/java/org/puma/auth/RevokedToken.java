package org.puma.auth;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Index;
import jakarta.persistence.Table;
import java.time.Instant;

/**
 * One revoked token, remembered by its {@code jti} until the token would have expired anyway.
 *
 * <p>The row's lifetime is bounded by {@link #expiresAt}: once the token is dead on its own terms
 * there is nothing left to revoke, so the row is swept (SPEC F15 - a revocation list that grows
 * forever is a memory leak with extra steps).
 */
@Entity
@Table(name = "revoked_tokens", indexes = {
        @Index(name = "idx_revoked_subject", columnList = "subject"),
        @Index(name = "idx_revoked_expires", columnList = "expiresAt")})
public class RevokedToken {
    @Id
    @Column(length = 64)
    private String jti;

    /** Mailbox the token belonged to; only used for `scope=mailbox` revocation. */
    @Column(nullable = false, length = 254)
    private String subject;

    /** When the token would have expired on its own - the point after which this row is useless. */
    @Column(nullable = false)
    private Instant expiresAt;

    @Column(nullable = false)
    private Instant revokedAt;

    protected RevokedToken() {}

    public RevokedToken(String jti, String subject, Instant expiresAt, Instant revokedAt) {
        this.jti = jti;
        this.subject = subject;
        this.expiresAt = expiresAt;
        this.revokedAt = revokedAt;
    }

    public String getJti() {
        return jti;
    }

    public String getSubject() {
        return subject;
    }

    public Instant getExpiresAt() {
        return expiresAt;
    }

    public Instant getRevokedAt() {
        return revokedAt;
    }
}
