package org.puma.auth;

import java.time.Instant;
import java.util.List;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Records the tokens that are currently outstanding (SPEC F14/F15).
 *
 * <p>Only used to make {@code scope=mailbox} revocation exact. Swept by expiry, exactly like the
 * revocation table, so it cannot grow without bound.
 */
@Service
public class TokenLedger {
    private final IssuedTokenRepository repository;

    @Autowired
    public TokenLedger(IssuedTokenRepository repository) {
        this.repository = repository;
    }

    private TokenLedger() {
        this.repository = null;
    }

    /** No-op ledger, used when revocation is switched off or by callers that do not need it. */
    public static TokenLedger none() {
        return new TokenLedger();
    }

    public boolean enabled() {
        return repository != null;
    }

    @Transactional
    public void record(String jti, String subject, Instant issuedAt, Instant expiresAt) {
        if (!enabled()) {
            return;
        }
        repository.deleteByExpiresAtBefore(issuedAt);
        repository.save(new IssuedToken(jti, subject, issuedAt, expiresAt));
    }

    /** Outstanding (unexpired) tokens of one mailbox. */
    public List<IssuedToken> liveFor(String subject, Instant now) {
        return enabled() ? repository.findBySubjectAndExpiresAtAfter(subject, now) : List.of();
    }

    public long count() {
        return enabled() ? repository.count() : 0;
    }
}
