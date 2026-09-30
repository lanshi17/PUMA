package org.puma.auth;

import org.springframework.data.jpa.repository.JpaRepository;

public interface RevokedTokenRepository extends JpaRepository<RevokedToken, String> {
    /** Bounded bookkeeping: drop rows whose token has expired and therefore needs no revocation. */
    long deleteByExpiresAtBefore(java.time.Instant cutoff);
}
