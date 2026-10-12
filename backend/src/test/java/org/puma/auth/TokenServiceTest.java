package org.puma.auth;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.catchThrowableOfType;

import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.Base64;
import org.junit.jupiter.api.Test;
import org.puma.api.ApiException;
import tools.jackson.databind.json.JsonMapper;

class TokenServiceTest {
    private static final String SECRET = "unit-test-secret-that-is-long-enough-0002";
    private static final Instant NOW = Instant.parse("2026-09-25T08:00:00Z");
    private static final String STUDENT = "zhang@stu.pku.edu.cn";

    private static TokenService service(AuthProperties properties) {
        return new TokenService(properties, JsonMapper.builder().build());
    }

    private static AuthProperties properties(int ttlDays, boolean requireEducation, String allowlist) {
        return new AuthProperties(true, SECRET, ttlDays, requireEducation, "stu,student", allowlist);
    }

    @Test
    void issuesTokensThatRoundTripTheMailboxAndExpiry() {
        TokenService tokens = service(properties(30, true, ""));
        TokenService.Issued issued = tokens.issue(STUDENT, NOW);
        assertThat(issued.email()).isEqualTo(STUDENT);
        assertThat(issued.expiresAt()).isEqualTo(NOW.plusSeconds(30 * 86_400L));
        assertThat(issued.token().split("\\.", -1)).hasSize(3);
        assertThat(issued.policy()).isEqualTo(properties(30, true, "").policyFingerprint());
        assertThat(tokens.verify(issued.token(), NOW)).isEqualTo(STUDENT);
        assertThat(tokens.verify(issued.token(), issued.expiresAt().minusSeconds(1))).isEqualTo(STUDENT);
    }

    @Test
    void rejectsTamperedExpiredAndForeignTokens() {
        TokenService tokens = service(properties(1, true, ""));
        String token = tokens.issue(STUDENT, NOW).token();
        assertThat(catchThrowableOfType(() -> tokens.verify(token + "x", NOW), ApiException.class).status())
                .isEqualTo(401);
        assertThat(catchThrowableOfType(() -> tokens.verify("a.b.c", NOW), ApiException.class).status()).isEqualTo(401);
        assertThat(catchThrowableOfType(() -> tokens.verify("", NOW), ApiException.class).status()).isEqualTo(401);
        assertThat(catchThrowableOfType(() -> tokens.verify(null, NOW), ApiException.class).status()).isEqualTo(401);
        assertThat(catchThrowableOfType(() -> tokens.verify(token, NOW.plusSeconds(2 * 86_400L)), ApiException.class)
                .status()).isEqualTo(401);
        assertThat(catchThrowableOfType(() -> tokens.verify(token, NOW.minusSeconds(3600)), ApiException.class).status())
                .isEqualTo(401);
        // A different secret must not verify, even with an identical payload.
        TokenService other = service(new AuthProperties(true, "another-secret-that-is-long-enough-00003",
                1, true, "stu,student", ""));
        assertThat(catchThrowableOfType(() -> other.verify(token, NOW), ApiException.class).status()).isEqualTo(401);
        // An unsigned token claiming alg=none is refused because the header must match HS256.
        String header = Base64.getUrlEncoder().withoutPadding()
                .encodeToString("{\"alg\":\"none\",\"typ\":\"JWT\"}".getBytes(StandardCharsets.UTF_8));
        assertThat(catchThrowableOfType(
                () -> tokens.verify(header + ".eyJzdWIiOiJhQHN0dS5lZHUuY24ifQ.", NOW), ApiException.class).status())
                .isEqualTo(401);
    }

    @Test
    void policyChangeInvalidatesPreviouslyIssuedTokens() {
        TokenService tokens = service(properties(30, true, ""));
        String token = tokens.issue(STUDENT, NOW).token();
        assertThat(tokens.verify(token, NOW)).isEqualTo(STUDENT);
        // Same secret, tightened policy: the token carries a stale fingerprint and must be refused.
        TokenService tightened = service(properties(30, true, "stu.pku.edu.cn"));
        assertThat(catchThrowableOfType(() -> tightened.verify(token, NOW), ApiException.class).status()).isEqualTo(401);
    }

    @Test
    void tokensCarryNoProviderOrFileSystemSecrets() {
        TokenService tokens = service(properties(30, true, ""));
        String token = tokens.issue(STUDENT, NOW).token();
        String payload = new String(Base64.getUrlDecoder().decode(token.split("\\.")[1]), StandardCharsets.UTF_8);
        assertThat(payload).contains("zhang@stu.pku.edu.cn").doesNotContain(SECRET).doesNotContain("/mnt/");
    }
}
