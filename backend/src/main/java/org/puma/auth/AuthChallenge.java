package org.puma.auth;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Index;
import jakarta.persistence.Table;
import java.time.Instant;

/**
 * One pending mailbox-ownership challenge (SPEC F16-F18).
 *
 * <p>The code itself is never stored: only a per-challenge random salt and its SHA-256 digest, so a
 * database dump does not hand out working codes. Single use is enforced by {@link #consumedAt}.
 */
@Entity
@Table(name = "auth_challenges", indexes = {
        @Index(name = "idx_challenge_email", columnList = "email, createdAt")})
public class AuthChallenge {
    @Id
    @Column(length = 36)
    private String id;

    @Column(nullable = false, length = 254)
    private String email;

    @Column(nullable = false, length = 64)
    private String salt;

    @Column(nullable = false, length = 64)
    private String codeHash;

    @Column(nullable = false)
    private Instant createdAt;

    @Column(nullable = false)
    private Instant expiresAt;

    @Column(nullable = false)
    private int attempts;

    private Instant consumedAt;

    protected AuthChallenge() {}

    public AuthChallenge(String id, String email, String salt, String codeHash, Instant createdAt, Instant expiresAt) {
        this.id = id;
        this.email = email;
        this.salt = salt;
        this.codeHash = codeHash;
        this.createdAt = createdAt;
        this.expiresAt = expiresAt;
        this.attempts = 0;
    }

    public String getId() {
        return id;
    }

    public Instant getCreatedAt() {
        return createdAt;
    }

    public String getEmail() {
        return email;
    }

    public String getSalt() {
        return salt;
    }

    public String getCodeHash() {
        return codeHash;
    }

    public Instant getExpiresAt() {
        return expiresAt;
    }

    public Instant getConsumedAt() {
        return consumedAt;
    }

    public int getAttempts() {
        return attempts;
    }

    public void setAttempts(int attempts) {
        this.attempts = attempts;
    }

    public void setConsumedAt(Instant consumedAt) {
        this.consumedAt = consumedAt;
    }
}
