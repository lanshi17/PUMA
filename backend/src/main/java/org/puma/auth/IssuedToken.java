package org.puma.auth;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Index;
import jakarta.persistence.Table;
import java.time.Instant;

/**
 * A token this service has issued and that has not expired yet - the only way to answer "which
 * tokens does this mailbox currently hold?" for {@code scope=mailbox} revocation.
 *
 * <p>Without it, "log out everywhere" could only mean "reject anything issued before instant X",
 * which either misses tokens issued in the same second as the logout or (with a rounded clock) kills
 * the freshly issued replacement token. The ledger is exact: revoke the rows that exist, keep the
 * new token the caller obtains afterwards.
 *
 * <p>Bounded the same way the revocation table is: a row lives only as long as its token could.
 */
@Entity
@Table(name = "issued_tokens", indexes = @Index(name = "idx_issued_subject", columnList = "subject"))
public class IssuedToken {
    @Id
    @Column(length = 64)
    private String jti;

    @Column(nullable = false, length = 254)
    private String subject;

    @Column(nullable = false)
    private Instant issuedAt;

    @Column(nullable = false)
    private Instant expiresAt;

    protected IssuedToken() {}

    public IssuedToken(String jti, String subject, Instant issuedAt, Instant expiresAt) {
        this.jti = jti;
        this.subject = subject;
        this.issuedAt = issuedAt;
        this.expiresAt = expiresAt;
    }

    public String getJti() {
        return jti;
    }

    public String getSubject() {
        return subject;
    }

    public Instant getIssuedAt() {
        return issuedAt;
    }

    public Instant getExpiresAt() {
        return expiresAt;
    }
}
