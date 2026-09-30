package org.puma.auth;

import java.time.Instant;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Server-side memory of revoked tokens (SPEC F13-F15).
 *
 * <p>Tokens are stateless, so revocation is the one thing that cannot be derived from the token
 * itself: it needs a list. The list is keyed by {@code jti}, scoped by {@code subject} (so a caller
 * can only ever revoke its own tokens), and swept by {@code expiresAt} (so it cannot grow without
 * bound).
 *
 * <p>{@link #none()} is the disabled/none-collaborator form: it answers "nothing is revoked" and
 * refuses to record anything, which is what a caller gets when revocation is switched off. That
 * keeps the "off" path honest instead of silently pretending to revoke.
 */
@Service
public class RevocationStore {
    private final RevokedTokenRepository repository;
    private final RevocationProperties properties;
    private final TokenLedger ledger;

    @org.springframework.beans.factory.annotation.Autowired
    public RevocationStore(RevokedTokenRepository repository, RevocationProperties properties, TokenLedger ledger) {
        this.repository = repository;
        this.properties = properties;
        this.ledger = ledger;
    }

    private RevocationStore() {
        this.repository = null;
        this.properties = new RevocationProperties();
        this.properties.setRevocationEnabled(false);
        this.ledger = TokenLedger.none();
    }

    /** Collaborator used when revocation is switched off (and by unit tests that do not need it). */
    public static RevocationStore none() {
        return new RevocationStore();
    }

    public boolean enabled() {
        return properties.isRevocationEnabled() && repository != null;
    }

    /**
     * Revokes one token. Idempotent: revoking an already-revoked token is not an error.
     *
     * @return 1 when this call is what revoked it, 0 when it was already revoked (or disabled)
     */
    @Transactional
    public int revoke(String jti, String subject, Instant expiresAt) {
        if (!enabled() || jti == null || jti.isBlank() || subject == null || expiresAt == null) {
            return 0;
        }
        sweep(Instant.now());
        if (repository.existsById(jti)) {
            return 0;
        }
        repository.save(new RevokedToken(jti, subject, expiresAt, Instant.now()));
        return 1;
    }

    /**
     * Revokes every token the mailbox currently holds ("log out everywhere").
     *
     * <p>Driven by the issuance ledger, so it is exact: tokens issued before this call die, the token
     * the caller obtains afterwards lives. Rows already revoked are not counted twice.
     */
    @Transactional
    public int revokeAll(String subject) {
        if (!enabled() || subject == null || subject.isBlank()) {
            return 0;
        }
        Instant now = Instant.now();
        sweep(now);
        int revoked = 0;
        for (IssuedToken outstanding : ledger.liveFor(subject, now)) {
            revoked += revoke(outstanding.getJti(), subject, outstanding.getExpiresAt());
        }
        // Deliberately *no* "forget every row of this mailbox" here. The rows are read first and wiped
        // second, so a token issued in between would be deleted from the ledger without ever being
        // revoked - it would then escape mailbox revocation for its whole lifetime. Keeping the rows is
        // harmless (an already-revoked row just makes the next revoke() return 0) and they are still
        // swept by expiry, so the ledger stays bounded.
        return revoked;
    }

    public boolean isRevoked(String jti) {
        if (!enabled() || jti == null || jti.isBlank()) {
            return false;
        }
        return repository.existsById(jti);
    }

    /** Drops rows whose token has expired anyway. Returns how many were dropped. */
    @Transactional
    public int sweep(Instant now) {
        if (!enabled()) {
            return 0;
        }
        return (int) repository.deleteByExpiresAtBefore(now);
    }

    public long count() {
        return enabled() ? repository.count() : 0;
    }
}
