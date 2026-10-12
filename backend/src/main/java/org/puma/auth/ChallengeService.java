package org.puma.auth;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.time.Instant;
import java.util.HexFormat;
import java.util.List;
import java.util.UUID;
import org.puma.api.ApiErrorCode;
import org.puma.api.ApiException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Issues and consumes mailbox-ownership codes (SPEC D / F16-F20).
 *
 * <p>Properties this class is responsible for, each with a failing test:
 * <ul>
 *   <li>the plaintext code is never stored (only salt + SHA-256) and never returned to the caller;</li>
 *   <li>a code is single use and belongs to exactly one mailbox;</li>
 *   <li>attempts per challenge are bounded, and challenges per mailbox per window are bounded,
 *       which together make a 6-digit code far too expensive to guess;</li>
 *   <li>if delivery fails the challenge is removed, so it cannot be used later with a guessed code.</li>
 * </ul>
 */
@Service
public class ChallengeService {
    private static final SecureRandom RANDOM = new SecureRandom();
    private static final int CODE_BOUND = 1_000_000;

    private final AuthChallengeRepository repository;
    private final OwnershipProperties properties;
    private final MailSender sender;

    public ChallengeService(AuthChallengeRepository repository, OwnershipProperties properties, MailSender sender) {
        this.repository = repository;
        this.properties = properties;
        this.sender = sender;
    }

    public record Issued(String email, Instant expiresAt) {
    }

    /** Creates a challenge, delivers the code and returns when it expires. */
    @Transactional
    public Issued issue(String email, Instant now) {
        long window = Math.max(1, properties.getWindowMinutes()) * 60L;
        long recent = repository.countByEmailAndCreatedAtAfter(email, now.minusSeconds(window));
        if (recent >= Math.max(1, properties.getMaxChallengesPerWindow())) {
            throw new ApiException(429, ApiErrorCode.INVALID_REQUEST,
                    "too many access codes requested for this mailbox; try again later");
        }
        repository.deleteByExpiresAtBefore(now);
        String code = String.format("%06d", RANDOM.nextInt(CODE_BOUND));
        String salt = HexFormat.of().formatHex(randomBytes(16));
        Instant expiresAt = now.plusSeconds(Math.max(1, properties.getCodeTtlMinutes()) * 60L);
        AuthChallenge challenge = new AuthChallenge(
                UUID.randomUUID().toString(), email, salt, digest(salt, code), now, expiresAt);
        repository.save(challenge);
        try {
            sender.sendCode(email, code);
        } catch (RuntimeException failure) {
            // Not delivered ⇒ not usable: a code nobody received must not stay valid (F19).
            repository.delete(challenge);
            throw failure;
        }
        return new Issued(email, expiresAt);
    }

    /**
     * Consumes a code, or throws 401. Never says *why* it failed (no oracle, F16).
     *
     * <p>{@code noRollbackFor = ApiException.class} is load-bearing, not decoration: the failed
     * attempt must be <em>committed</em> before the 401 is thrown. With the default rollback the
     * attempt counter was silently discarded on every wrong code, so {@code max-attempts} never
     * charged anything and the one-time code became guessable at will. The test that caught it asserts
     * the counter, not just the status code.
     */
    @Transactional(noRollbackFor = ApiException.class)
    public void consume(String email, String code, Instant now) {
        if (code == null || !code.matches("\\d{6}")) {
            throw TokenService.unauthorized();
        }
        List<AuthChallenge> pending = repository.findByEmailAndConsumedAtIsNullOrderByCreatedAtDesc(email);
        int maxAttempts = Math.max(1, properties.getMaxAttempts());
        for (AuthChallenge challenge : pending) {
            if (challenge.getConsumedAt() != null || challenge.getExpiresAt().isBefore(now)
                    || challenge.getAttempts() >= maxAttempts) {
                continue;
            }
            if (MessageDigest.isEqual(
                    digest(challenge.getSalt(), code).getBytes(StandardCharsets.UTF_8),
                    challenge.getCodeHash().getBytes(StandardCharsets.UTF_8))) {
                challenge.setConsumedAt(now);
                repository.save(challenge);
                return;
            }
            // Charge the attempt to the newest usable challenge, then stop: trying older ones in the
            // same request would multiply the attempts an attacker gets per HTTP call.
            challenge.setAttempts(challenge.getAttempts() + 1);
            repository.save(challenge);
            break;
        }
        throw TokenService.unauthorized();
    }

    private static byte[] randomBytes(int length) {
        byte[] bytes = new byte[length];
        RANDOM.nextBytes(bytes);
        return bytes;
    }

    private static String digest(String salt, String code) {
        try {
            MessageDigest sha = MessageDigest.getInstance("SHA-256");
            sha.update(salt.getBytes(StandardCharsets.UTF_8));
            sha.update((byte) ':');
            sha.update(code.getBytes(StandardCharsets.UTF_8));
            return HexFormat.of().formatHex(sha.digest());
        } catch (java.security.NoSuchAlgorithmException exception) {
            throw new IllegalStateException("SHA-256 is unavailable", exception);
        }
    }
}
