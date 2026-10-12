package org.puma.auth;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.catchThrowableOfType;

import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.Base64;
import java.util.List;
import java.util.Random;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import org.junit.jupiter.api.Test;
import org.puma.api.ApiErrorCode;
import org.puma.api.ApiException;
import tools.jackson.databind.json.JsonMapper;

/**
 * SPEC S2 / F8: token verification is a security boundary, so it must be total — every hostile
 * input ends in exactly one of two ways: 401, or (only when the token decodes to the very same
 * bytes) the mailbox it was issued to. It never throws anything else, never returns another
 * mailbox, and never accepts a token it did not sign.
 *
 * <p>Fixed-seed {@link Random} instead of jqwik (unavailable offline). Boundary cases are pinned in
 * both directions, because a one-sided "rejects everything odd" property cannot catch the
 * fail-closed bug it is supposed to guard (a verifier that rejects too much would break login).
 */
class TokenServicePropertyTest {
    private static final String SECRET = "property-test-secret-long-enough-00004";
    private static final Instant NOW = Instant.parse("2026-09-28T08:00:00Z");
    private static final String STUDENT = "zhang@stu.pku.edu.cn";
    private static final long SEED = 2026_09_28L;
    private static final int MUTATIONS = 500;
    private static final String ALPHABET =
            "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
    private static final Base64.Decoder DECODER = Base64.getUrlDecoder();
    private static final Base64.Encoder ENCODER = Base64.getUrlEncoder().withoutPadding();

    private static AuthProperties properties() {
        return new AuthProperties(true, SECRET, 30, true, "stu,student", "");
    }

    private static TokenService service() {
        return new TokenService(properties(), JsonMapper.builder().build());
    }

    @Test
    void neverAcceptsATamperedTokenAndNeverThrowsAnythingElse() {
        TokenService tokens = service();
        String original = tokens.issue(STUDENT, NOW).token();
        String[] originalParts = original.split("\\.", -1);
        byte[] originalSignature = DECODER.decode(originalParts[2]);
        byte[] originalPayload = DECODER.decode(originalParts[1]);
        Random random = new Random(SEED);
        int accepted = 0;

        for (int index = 0; index < MUTATIONS; index++) {
            String mutated = mutate(original, random);
            String mailbox = null;
            ApiException rejected = null;
            Throwable other = null;
            try {
                mailbox = tokens.verify(mutated, NOW);
            } catch (ApiException expected) {
                rejected = expected;
            } catch (Throwable unexpected) {
                other = unexpected;
            }
            assertThat(other)
                    .as("变异体 %d 抛出了非 ApiException：<%s>", index, mutated)
                    .isNull();
            if (rejected != null) {
                assertThat(rejected.status()).isEqualTo(401);
                assertThat(rejected.code()).isEqualTo(ApiErrorCode.UNAUTHORIZED);
                continue;
            }
            String[] parts = mutated.split("\\.", -1);
            assertThat(parts).as("被接受的变异体必须仍是三段式: <%s>", mutated).hasSize(3);
            assertThat(mailbox).as("不得返回别的邮箱: <%s>", mutated).isEqualTo(STUDENT);
            assertThat(DECODER.decode(parts[2]))
                    .as("被接受的变异体其签名字节必须与原令牌完全一致: <%s>", mutated)
                    .isEqualTo(originalSignature);
            assertThat(DECODER.decode(parts[1]))
                    .as("被接受的变异体其载荷字节必须与原令牌完全一致: <%s>", mutated)
                    .isEqualTo(originalPayload);
            accepted++;
        }
        // 绝大多数变异必须被拒；被接受者只能是"编码不同、解码后字节相同"，上面已逐字节证明。
        assertThat(accepted).isLessThan(MUTATIONS / 10);
    }

    private static String mutate(String token, Random random) {
        int position = random.nextInt(token.length());
        char replacement = ALPHABET.charAt(random.nextInt(ALPHABET.length()));
        return switch (random.nextInt(5)) {
            case 0 -> token.substring(0, position) + replacement + token.substring(position + 1);
            case 1 -> token.substring(0, position) + token.substring(position + 1);
            case 2 -> token.substring(0, position) + "x" + token.substring(position);
            case 3 -> token.substring(0, position) + "." + token.substring(position);
            default -> token.substring(0, position) + replacement;
        };
    }

    @Test
    void rejectsEveryTruncationAndStructuralMutation() {
        TokenService tokens = service();
        String token = tokens.issue(STUDENT, NOW).token();

        for (int length = 0; length < token.length(); length++) {
            assertUnauthorized(tokens, token.substring(0, length), "截断到 " + length);
        }
        for (String structural : List.of(
                token + "x", "x" + token, token.replace(".", ""), token.replace(".", ".."), "a.b.c",
                "..", ".", "", "   ", "\t", "null", "a".repeat(5_000), token + "." + token,
                "Bearer " + token, token.toUpperCase(java.util.Locale.ROOT))) {
            assertUnauthorized(tokens, structural, "结构变异");
        }
        for (String header : List.of("{\"alg\":\"none\",\"typ\":\"JWT\"}", "{\"alg\":\"HS512\",\"typ\":\"JWT\"}",
                "{\"typ\":\"JWT\"}", "{}", "null")) {
            String crafted = ENCODER.encodeToString(header.getBytes(StandardCharsets.UTF_8))
                    + token.substring(token.indexOf('.'));
            assertUnauthorized(tokens, crafted, "头替换 " + header);
        }
        assertUnauthorized(tokens, null, "null");
    }

    @Test
    void enforcesExpiryAndIssuedAtBoundariesInBothDirections() {
        TokenService tokens = service();
        String fingerprint = properties().policyFingerprint();

        assertThat(tokens.verify(craft(fingerprint, STUDENT, NOW.getEpochSecond() - 10, NOW.getEpochSecond() + 1), NOW))
                .as("exp 在 1 秒后必须仍然有效（「拒绝一切」式的失效同样是缺陷）")
                .isEqualTo(STUDENT);
        assertThat(tokens.verify(craft(fingerprint, STUDENT, NOW.getEpochSecond(), NOW.getEpochSecond() + 60), NOW))
                .as("iat 在 60 秒时钟偏移内必须仍然有效")
                .isEqualTo(STUDENT);

        assertUnauthorized(tokens, craft(fingerprint, STUDENT, NOW.getEpochSecond() - 60, NOW.getEpochSecond()),
                "exp == now");
        assertUnauthorized(tokens, craft(fingerprint, STUDENT, NOW.getEpochSecond() + 61,
                NOW.getEpochSecond() + 3_600), "iat == now+61");
        assertUnauthorized(tokens, craft("deadbeefdeadbeef", STUDENT, NOW.getEpochSecond() - 1,
                NOW.getEpochSecond() + 60), "策略指纹不符");
        assertUnauthorized(tokens, sign("{\"iss\":\"other\",\"sub\":\"" + STUDENT + "\",\"iat\":"
                + (NOW.getEpochSecond() - 1) + ",\"exp\":" + (NOW.getEpochSecond() + 60)
                + ",\"pol\":\"" + fingerprint + "\"}"), "签发者不符");

        // 独立验证者 D3：签发者/策略/sub 全对，只有**声明类型**不对，也必须 401。
        // 注意：每个载荷都必须带一个合法 jti，否则它们会因为"缺 id"被拒（S19 之后的另一条规则），
        // 于是这些断言就变成了空断言 —— 变异层实测抓到过这一点（MUT-BE-15/16 曾因此存活）。
        String ok = "{\"iss\":\"puma\",\"pol\":\"" + fingerprint + "\",\"sub\":\"" + STUDENT
                + "\",\"jti\":\"crafted-claims\",";
        for (String claims : List.of("[]", "null", "", "not json", "{\"iss\":\"puma\"}",
                "{\"iss\":\"puma\",\"pol\":\"" + fingerprint
                        + "\",\"sub\":123,\"jti\":\"crafted-claims\",\"exp\":9999999999,\"iat\":1}",
                ok + "\"iat\":\"1\",\"exp\":9999999999}",
                ok + "\"iat\":1,\"exp\":\"9999999999\"}",
                "{\"iss\":\"puma\",\"pol\":\"" + fingerprint
                        + "\",\"sub\":\"\",\"jti\":\"crafted-claims\",\"iat\":1,\"exp\":9999999999}",
                "{\"iss\":\"puma\",\"pol\":\"" + fingerprint
                        + "\",\"sub\":\"   \",\"jti\":\"crafted-claims\",\"iat\":1,\"exp\":9999999999}")) {
            assertUnauthorized(tokens, sign(claims), "载荷 " + claims);
        }

        // 独立验证者 N3：`isBlank()` 不认 NBSP / 零宽字符，也不管 `sub` 是不是邮箱形态。
        // 注意这里必须用 craft(...) 直接构造**已签名**令牌：上面那圈还会再 sign(claims) 一次，
        // 而 craft(...) 返回的已经是签好的令牌，再签一遍载荷就到不了 subject 校验（摆设型护甲）。
        for (String subject : List.of("\u00A0", "\u200B", "s@stu.pku.edu.cn\u00A0", "@stu.pku.edu.cn",
                "s@", "s@@stu.pku.edu.cn", "s@.pku.edu.cn", "s@stu.pku.edu.cn.", "..s@pku.edu.cn",
                "a@b..c", "a@-b.c", "a@b-.c", "<script>alert(1)</script>@example.com")) {
            assertUnauthorized(tokens, craft(fingerprint, subject, 1, 9999999999L), "sub=" + subject);
        }

        // 反向对照（不想变成"一律 401"）：域名**没有点**但形态正常的身份必须通过 —— 白名单里
        // 可能就是个内网域（如 `s@internal`），签发侧会接受它；校验侧若额外要求"含点"，
        // 就会出现"能登录、之后每个请求 401"。这条反向对照正是为那个耦合设的。
        assertThat(tokens.verify(craft(fingerprint, "s@localhost", 1, 9999999999L), NOW))
                .as("无点域名（白名单场景）必须往返一致")
                .isEqualTo("s@localhost");
    }

    /**
     * 签发 → 校验**往返一致性**：凡是 {@link EmailPolicy} 接受的邮箱，都必须能签发出一条
     * {@link TokenService#verify} 也接受的令牌。
     *
     * <p>这是对着独立验证者第②条保留意见设的机制：校验侧的"形状规则"与签发侧的语法是两份代码，
     * 一旦**校验侧比签发侧更窄**，就会出现"登录成功、之后每个请求 401"。
     *
     * <p>独立验证者第一版这条测试只算"半承重"（N10/N11）：那一档"无点内网域"配置**贡献 0 个样本**
     * （签发侧 `EmailPolicy.normalize` 要求域名至少两个标签，无点域**根本发不出来**），而语料也
     * 没有覆盖签发侧 `LOCAL_PART` 允许的全部特殊字符（撇号类）。现在改成：
     * ① 逐字符扫描签发侧的 atext 字符集（`!#$%&amp;'*+/=?^_`{|}~`）× 两个机构域；
     * ② 覆盖边界形态（64 字符局部、最短两标签域、大小写、首尾空格）；
     * ③ **逐配置**断言"被接受的样本数 &gt; 0"，空档必须让测试红，而不是静默贡献 0。
     */
    @Test
    void everyMailboxThePolicyAcceptsRoundTripsThroughIssueAndVerify() {
        record Config(String name, boolean requireEducation, String allowlist) {
        }
        List<Config> configs = List.of(
                new Config("教育域 + 学生标签", true, ""),
                new Config("白名单 pku.edu.cn", true, "pku.edu.cn"),
                new Config("白名单 ucl.ac.uk（另一个机构）", true, "ucl.ac.uk"),
                new Config("关闭教育域要求", false, ""));

        List<String> candidates = new java.util.ArrayList<>();
        for (String domain : List.of("stu.pku.edu.cn", "stu.ucl.ac.uk")) {
            // ① 签发侧 LOCAL_PART 允许的每一个特殊字符都必须能往返（N11：撇号类此前是空洞）
            for (char special : "!#$%&'*+/=?^_`{|}~".toCharArray()) {
                candidates.add("a" + special + "b@" + domain);
            }
            candidates.add("o'brien@" + domain);
            candidates.add("first.last@" + domain);
            candidates.add("zhang+phd@" + domain);
            candidates.add("x".repeat(64) + "@" + domain);
            candidates.add("STUDENT@" + domain.toUpperCase(java.util.Locale.ROOT));
            candidates.add("  spaced@" + domain + "  ");
        }
        candidates.add("a@b.co");                                    // 最短合法两标签域
        candidates.add("a.smith@stu.ucl.ac.uk");
        candidates.add("zhang@pku.edu.cn");                          // 非学生标签：必须被策略拒绝
        candidates.add("zhang@stu.pku.edu.cn");
        Random random = new Random(SEED);
        for (int index = 0; index < 200; index++) {
            String local = "user" + random.nextInt(100_000) + (random.nextBoolean() ? "+tag" : "'s");
            String domain = random.nextBoolean() ? "stu.pku.edu.cn" : "stu.ucl.ac.uk";
            candidates.add(local + "@" + domain);
        }

        int total = 0;
        for (Config config : configs) {
            AuthProperties properties = new AuthProperties(
                    true, SECRET, 30, config.requireEducation(), "stu,student", config.allowlist());
            EmailPolicy policy = new EmailPolicy(properties);
            TokenService tokens = new TokenService(properties, JsonMapper.builder().build());
            int accepted = 0;
            for (String candidate : candidates) {
                String normalized;
                try {
                    normalized = policy.normalize(candidate);
                    policy.requireEligible(normalized);
                } catch (ApiException notEligible) {
                    continue;   // 策略不接受就不该出现在往返断言里
                }
                String token = tokens.issue(normalized, NOW).token();
                assertThat(tokens.verify(token, NOW))
                        .as("配置「%s」：%s 被策略接受，就必须能被校验侧接受（校验侧更窄 = 登录后必 401）",
                                config.name(), normalized)
                        .isEqualTo(normalized);
                accepted++;
            }
            assertThat(accepted)
                    .as("配置「%s」必须真的有被接受的样本 —— 空档会让这条不变量看起来承重、其实没走到（N10）",
                            config.name())
                    .isGreaterThan(0);
            total += accepted;
        }
        assertThat(total).as("这条属性测试必须有真实样本，否则它是空的").isGreaterThan(300);
    }

    private static void assertUnauthorized(TokenService tokens, String token, String why) {
        ApiException rejected = catchThrowableOfType(() -> tokens.verify(token, NOW), ApiException.class);
        assertThat(rejected).as("%s 必须被拒绝为 401", why).isNotNull();
        assertThat(rejected.status()).isEqualTo(401);
        assertThat(rejected.code()).isEqualTo(ApiErrorCode.UNAUTHORIZED);
    }

    /** Builds a correctly signed token with chosen claims, so boundary values can be probed. */
    /**
     * Crafts a token as a *secret holder* would. Since SPEC S19 every accepted token must carry a
     * {@code jti} (otherwise it could not be revoked), so the helper adds one; the cases below are
     * about exp/iat/subject hygiene, not about the missing-id rejection (that has its own test).
     */
    private static String craft(String fingerprint, String subject, long issuedAt, long expiresAt) {
        return sign("{\"iss\":\"puma\",\"sub\":\"" + subject + "\",\"iat\":" + issuedAt
                + ",\"exp\":" + expiresAt + ",\"jti\":\"crafted-" + subject.hashCode() + "-" + expiresAt + "\""
                + ",\"pol\":\"" + fingerprint + "\"}");
    }

    private static String sign(String claimsJson) {
        String header = ENCODER.encodeToString("{\"alg\":\"HS256\",\"typ\":\"JWT\"}".getBytes(StandardCharsets.UTF_8));
        String payload = ENCODER.encodeToString(claimsJson.getBytes(StandardCharsets.UTF_8));
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(SECRET.getBytes(StandardCharsets.UTF_8), "HmacSHA256"));
            return header + "." + payload + "."
                    + ENCODER.encodeToString(mac.doFinal((header + "." + payload).getBytes(StandardCharsets.UTF_8)));
        } catch (java.security.GeneralSecurityException exception) {
            throw new IllegalStateException(exception);
        }
    }
}
