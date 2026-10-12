package org.puma.auth;

import java.time.Instant;
import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;

public interface IssuedTokenRepository extends JpaRepository<IssuedToken, String> {
    List<IssuedToken> findBySubjectAndExpiresAtAfter(String subject, Instant now);

    long deleteByExpiresAtBefore(Instant cutoff);
}
