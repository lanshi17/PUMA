package org.puma.auth;

import static org.assertj.core.api.Assertions.assertThat;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.time.Instant;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.regex.Pattern;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

/**
 * SPEC S20-S25 / F16-F20：邮箱归属验证（`mode=code` + `delivery=sink`）。
 *
 * <p>这一组测试的重心不是"好路径能走通"，而是**每一条拒绝都必须真的在拒绝**，同时**每条拒绝旁边
 * 都有一个"本该成功"的反向对照**：只在错误码上做断言的测试无法区分"码校验生效"和"这个功能根本
 * 用不了"（SPEC M12）。
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT, properties = {
        "spring.datasource.url=jdbc:h2:mem:puma-ownership;DB_CLOSE_DELAY=-1",
        "spring.jpa.hibernate.ddl-auto=create-drop",
        "puma.pipeline-timeout-seconds=1",
        "puma.auth.required=true", "puma.auth.secret=ownership-test-secret-long-enough-01",
        "puma.auth.ownership.mode=code",
        "puma.auth.ownership.delivery=sink",
        "puma.auth.ownership.max-attempts=3",
        "puma.auth.ownership.max-challenges-per-window=2",
        "puma.auth.ownership.code-ttl-minutes=5"
})
class MailboxOwnershipTest {
    private static final String STUDENT = "zhang@stu.pku.edu.cn";
    private static final String OTHER = "li@stu.pku.edu.cn";
    private static final Pattern SIX_DIGITS = Pattern.compile("(?<!\\d)\\d{6}(?!\\d)");

    private static final HttpClient CLIENT = HttpClient.newBuilder()
            .connectTimeout(Duration.ofSeconds(5)).followRedirects(HttpClient.Redirect.NEVER).build();

    @LocalServerPort int port;
    @Autowired SinkMailSender sink;
    @Autowired AuthChallengeRepository challenges;
    @Autowired ObjectMapper mapper;
    @Autowired OwnershipProperties properties;

    @BeforeEach
    void resetMailbox() {
        // 先钉住"测试配置真的生效了"：否则这些属性没绑上时，下面的断言会以默认值静默通过/失败。
        assertThat(properties.getMode()).isEqualTo("code");
        assertThat(properties.getMaxAttempts()).isEqualTo(3);
        assertThat(properties.getMaxChallengesPerWindow()).isEqualTo(2);
        assertThat(properties.getCodeTtlMinutes()).isEqualTo(5);
        sink.clear();
        challenges.deleteAll();
    }

    @Test
    void attemptBudgetIsChargedPerChallenge() throws Exception {
        challenge(STUDENT);
        String real = sink.lastCodeFor(STUDENT);
        String wrong = real.equals("000000") ? "111111" : "000000";
        assertThat(token(STUDENT, wrong).statusCode()).isEqualTo(401);
        List<AuthChallenge> rows = challenges.findAll();
        System.out.println("[ownership] attempts after one wrong code = "
                + rows.stream().map(AuthChallenge::getAttempts).toList());
        assertThat(rows.get(0).getAttempts()).isEqualTo(1);
    }

    @Test
    void theCodeFromTheMailboxUnlocksExactlyThatMailbox() throws Exception {
        HttpResponse<String> challenge = challenge(STUDENT);
        assertThat(challenge.statusCode()).isEqualTo(202);
        JsonNode body = mapper.readTree(challenge.body());
        assertThat(body.path("email").asString()).isEqualTo(STUDENT);
        assertThat(body.path("delivery").asString()).isEqualTo("email");
        assertThat(SIX_DIGITS.matcher(challenge.body()).find())
                .as("响应里绝不能回显验证码：%s", challenge.body()).isFalse();

        String code = sink.lastCodeFor(STUDENT);
        assertThat(code).as("邮件必须真的投递出 6 位码").isNotNull().matches("\\d{6}");

        HttpResponse<String> token = token(STUDENT, code);
        assertThat(token.statusCode()).as("正确验证码必须能换到令牌：%s", token.body()).isEqualTo(200);
        String issued = mapper.readTree(token.body()).path("token").asString();
        assertThat(me(issued).statusCode()).isEqualTo(200);

        assertThat(token(STUDENT, code).statusCode()).as("同一枚码不能二次使用（S22）").isEqualTo(401);
    }

    @Test
    void wrongCodesExhaustTheAttemptBudgetAndEvenTheRightCodeThenFails() throws Exception {
        assertThat(challenge(STUDENT).statusCode()).isEqualTo(202);
        String real = sink.lastCodeFor(STUDENT);
        String wrong = real.equals("000000") ? "111111" : "000000";

        for (int attempt = 0; attempt < 3; attempt++) {
            assertThat(token(STUDENT, wrong).statusCode()).as("错误码必须被拒").isEqualTo(401);
        }
        assertThat(token(STUDENT, real).statusCode())
                .as("尝试次数用完后再给正确码也必须被拒（F16：爆破预算是有界的）")
                .isEqualTo(401);
        assertThat(token(STUDENT, null).statusCode()).as("缺码必须被拒（F20）").isEqualTo(401);
        assertThat(token(STUDENT, "").statusCode()).isEqualTo(401);
        assertThat(token(STUDENT, "abcdef").statusCode()).isEqualTo(401);
    }

    @Test
    void expiredCodesAreRejectedButAFreshOneStillWorks() throws Exception {
        challenge(STUDENT);
        String stale = sink.lastCodeFor(STUDENT);
        expireEveryPendingChallenge();
        assertThat(token(STUDENT, stale).statusCode()).as("过期码必须被拒").isEqualTo(401);

        // 反向对照：重新签发（窗口内还允许第二次）后，新码必须能用，否则"拒绝"可能只是坏了。
        assertThat(challenge(STUDENT).statusCode()).isEqualTo(202);
        String fresh = sink.lastCodeFor(STUDENT);
        assertThat(fresh).isNotEqualTo(stale);
        assertThat(token(STUDENT, fresh).statusCode()).isEqualTo(200);
    }

    @Test
    void aCodeForOneMailboxNeverUnlocksAnother() throws Exception {
        challenge(STUDENT);
        String code = sink.lastCodeFor(STUDENT);

        assertThat(token(OTHER, code).statusCode()).as("跨邮箱使用必须被拒（F17）").isEqualTo(401);
        assertThat(token(STUDENT, code).statusCode())
                .as("跨邮箱的失败尝试不能消耗掉这枚码（反向对照）")
                .isEqualTo(200);
    }

    @Test
    void issuingCodesIsRateLimitedPerMailbox() throws Exception {
        assertThat(challenge(STUDENT).statusCode()).isEqualTo(202);
        assertThat(challenge(STUDENT).statusCode()).isEqualTo(202);
        assertThat(challenge(STUDENT).statusCode())
                .as("同一邮箱在窗口内签发次数有上限（F16）")
                .isEqualTo(429);
        assertThat(challenge(OTHER).statusCode()).as("限流只针对该邮箱（反向对照）").isEqualTo(202);
    }

    @Test
    void codesAreRandomEnoughThatTheyCannotBeAConstant() throws Exception {
        Set<String> codes = new HashSet<>();
        for (String email : List.of("a@stu.pku.edu.cn", "b@stu.pku.edu.cn", "c@stu.pku.edu.cn")) {
            assertThat(challenge(email).statusCode()).isEqualTo(202);
            codes.add(sink.lastCodeFor(email));
        }
        // 三个不同邮箱的码全部相同 = 码是常量 = 等价于没有归属验证（MUT-BE-43 的死因）。
        assertThat(codes).as("验证码不能是固定值").hasSizeGreaterThan(1);
    }

    @Test
    void challengeRejectsBadMailboxesWithTheSameCodesAsToken() throws Exception {
        for (String email : List.of("someone@gmail.com", "not-an-email", "", "root@localhost")) {
            int fromChallenge = challenge(email).statusCode();
            int fromToken = token(email, "123456").statusCode();
            assertThat(fromChallenge)
                    .as("challenge 与 token 对 %s 必须同码，否则 challenge 就是新的枚举 oracle（F18）", email)
                    .isEqualTo(fromToken);
            assertThat(fromChallenge).isIn(400, 403);
            assertThat(challenge(email).statusCode()).isEqualTo(fromChallenge);
        }
    }

    @Test
    void thePlaintextCodeIsNeverStoredAndNeverLeaks() throws Exception {
        challenge(STUDENT);
        String code = sink.lastCodeFor(STUDENT);

        List<AuthChallenge> rows = challenges.findAll();
        assertThat(rows).isNotEmpty();
        Set<String> storedValues = new HashSet<>();
        for (AuthChallenge row : rows) {
            storedValues.add(row.getSalt());
            storedValues.add(row.getCodeHash());
            assertThat(row.getSalt()).as("盐必须是随机十六进制").matches("[0-9a-f]{32}");
            assertThat(row.getCodeHash()).as("只存摘要").matches("[0-9a-f]{64}");
            assertThat(row.getCodeHash()).as("库里不能出现明文码（F18）").doesNotContain(code);
        }
        assertThat(storedValues).doesNotContain(code);

        // 用一枚"形状正确但错误"的码触发失败响应
        String failureBody = token(STUDENT, code.equals("999999") ? "999998" : "999999").body();
        assertThat(failureBody).as("错误响应里不能带码：%s", failureBody).doesNotContain(code);
        assertThat(SIX_DIGITS.matcher(failureBody).find())
                .as("错误响应里连 6 位数字的形状都不该有：%s", failureBody)
                .isFalse();
    }

    // ------------------------------------------------------------------ helpers

    private void expireEveryPendingChallenge() {
        Instant past = Instant.now().minusSeconds(3600);
        for (AuthChallenge row : challenges.findAll()) {
            challenges.save(new AuthChallenge(row.getId(), row.getEmail(), row.getSalt(), row.getCodeHash(),
                    past.minusSeconds(60), past));
        }
    }

    private HttpResponse<String> challenge(String email) throws Exception {
        return post("/api/v1/auth/challenge", "{\"email\":\"" + email + "\"}");
    }

    private HttpResponse<String> token(String email, String code) throws Exception {
        String body = code == null
                ? "{\"email\":\"" + email + "\"}"
                : "{\"email\":\"" + email + "\",\"code\":\"" + code + "\"}";
        return post("/api/v1/auth/token", body);
    }

    private HttpResponse<String> me(String token) throws Exception {
        return CLIENT.send(HttpRequest.newBuilder(URI.create(base() + "/api/v1/auth/me"))
                .timeout(Duration.ofSeconds(10))
                .header("Authorization", "Bearer " + token).GET().build(),
                HttpResponse.BodyHandlers.ofString());
    }

    private HttpResponse<String> post(String path, String body) throws Exception {
        return CLIENT.send(HttpRequest.newBuilder(URI.create(base() + path))
                .timeout(Duration.ofSeconds(10))
                .header("Content-Type", "application/json")
                .POST(HttpRequest.BodyPublishers.ofString(body)).build(),
                HttpResponse.BodyHandlers.ofString());
    }

    private String base() {
        return "http://127.0.0.1:" + port;
    }
}
