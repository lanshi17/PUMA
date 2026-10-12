package org.puma.auth;

import java.time.Instant;
import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;

public interface AuthChallengeRepository extends JpaRepository<AuthChallenge, String> {
    List<AuthChallenge> findByEmailAndConsumedAtIsNullOrderByCreatedAtDesc(String email);

    long countByEmailAndCreatedAtAfter(String email, Instant since);

    long deleteByExpiresAtBefore(Instant cutoff);
}
