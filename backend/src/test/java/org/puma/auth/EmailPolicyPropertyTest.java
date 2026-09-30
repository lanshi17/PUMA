package org.puma.auth;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.catchThrowableOfType;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Random;
import java.util.regex.Pattern;
import org.junit.jupiter.api.Test;
import org.puma.api.ApiErrorCode;
import org.puma.api.ApiException;

/**
 * SPEC S3 / F3: the mailbox policy must be total and must never accept anything that is not a
 * lowercase ASCII student mailbox under an education domain.
 *
 * <p>No property library is available offline (no jqwik), so this is the documented substitute: a
 * fixed-seed {@link Random} over a hostile alphabet plus hand-picked boundary cases. It cannot
 * shrink a counter-example, and it only explores the space the generator describes.
 *
 * <p>Both directions are pinned: the generated invariant is one-sided (eligible ⇒ well-formed), so
 * {@link #pinsBothDirectionsOfTheEligibilityRule()} adds the opposite bound with known-good and
 * known-bad fixtures. A one-sided invariant alone cannot catch a fail-closed bug.
 */
class EmailPolicyPropertyTest {
    private static final String SECRET = "property-test-secret-long-enough-00003";
    private static final Pattern DNS_LABEL = Pattern.compile("^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$");
    private static final int CASES = 2_000;
    private static final long SEED = 2026_09_28L;

    private static final String[] LOCAL_PIECES = {
        "zhang", "a.b", "A.SMITH", "+tag", "o'brien", "x", "..", ".lead", "trail.", "a b", "a\tb",
        "用户", "\u00e9", "a\u0000b", "a", "z".repeat(65), "!", "#", "%", "&", "*", "/", "=", "?", "^",
        "_", "`", "{", "|", "}", "~",
    };
    private static final String[] DOMAIN_PIECES = {
        "pku.edu.cn", "stu.pku.edu.cn", "STU.PKU.EDU.CN", "x.edu", "stu.edu", "example.com",
        "stu.example.com", "ucl.ac.uk", "stu.ucl.ac.uk", "localhost", "1.2.3.4", "x..edu", ".edu",
        "edu.", "-bad.edu", "bad-.edu", "a".repeat(64) + ".edu", "\u5927\u5b66.edu", "edu", "",
        "edu.c", "stu\tedu.cn", "sub.stu.pku.edu.cn",
    };

    private static EmailPolicy policy(boolean requireEducation, String prefixes, String allowlist) {
        return new EmailPolicy(new AuthProperties(true, SECRET, 30, requireEducation, prefixes, allowlist));
    }

    private static String randomAddress(Random random) {
        String local = LOCAL_PIECES[random.nextInt(LOCAL_PIECES.length)];
        String domain = DOMAIN_PIECES[random.nextInt(DOMAIN_PIECES.length)];
        String shape = switch (random.nextInt(6)) {
            case 0 -> local + "@" + domain;
            case 1 -> " " + local + "@" + domain + " ";
            case 2 -> local + "@" + domain + "@" + domain;
            case 3 -> local + domain;
            case 4 -> "@" + domain;
            default -> local + "@" + domain + ".";
        };
        return shape;
    }

    @Test
    void acceptsOnlyLowercaseAsciiStudentMailboxesUnderEducationDomains() {
        EmailPolicy policy = policy(true, "stu,student", "");
        Random random = new Random(SEED);
        List<String> accepted = new ArrayList<>();

        for (int index = 0; index < CASES; index++) {
            String raw = randomAddress(random);
            String normalized;
            try {
                normalized = policy.normalize(raw);
            } catch (ApiException malformed) {
                assertThat(malformed.status()).as("畸形地址必须是 400: <%s>", raw).isEqualTo(400);
                assertThat(malformed.code()).isEqualTo(ApiErrorCode.INVALID_REQUEST);
                continue;
            }
            accepted.add(normalized);
            assertThat(policy.normalize(normalized))
                    .as("规范化必须幂等: <%s> -> <%s>", raw, normalized)
                    .isEqualTo(normalized);
            assertThat(normalized.chars().allMatch(code -> code >= 0x21 && code <= 0x7e))
                    .as("接受者不得含控制字符或非 ASCII: <%s>", normalized)
                    .isTrue();
            assertThat(normalized).isEqualTo(normalized.toLowerCase(Locale.ROOT));
            assertThat(normalized.length()).isLessThanOrEqualTo(254);
            assertThat(normalized.chars().filter(code -> code == '@').count()).isEqualTo(1);

            String local = normalized.substring(0, normalized.indexOf('@'));
            String domain = normalized.substring(normalized.indexOf('@') + 1);
            assertThat(local.length()).as("本地部分长度: <%s>", normalized).isLessThanOrEqualTo(64);
            assertThat(local).doesNotStartWith(".").doesNotEndWith(".").doesNotContain("..");
            String[] labels = domain.split("\\.", -1);
            assertThat(labels).as("域至少两级: <%s>", normalized).hasSizeGreaterThanOrEqualTo(2);
            for (String label : labels) {
                assertThat(DNS_LABEL.matcher(label).matches())
                        .as("域标签必须是合法 DNS 标签: <%s> in <%s>", label, normalized)
                        .isTrue();
            }
            assertThat(labels[labels.length - 1].length()).isGreaterThanOrEqualTo(2);

            boolean eligible = policy.isEligible(normalized);
            if (eligible) {
                assertThat(List.of(labels[labels.length - 1], labels[labels.length - 2]))
                        .as("教育域标记必须出现在域末两级: <%s>", normalized)
                        .containsAnyOf("edu", "ac");
                assertThat(List.of(labels).subList(0, labels.length - 2))
                        .as("学生标签必须在注册域之外: <%s>", normalized)
                        .anyMatch(label -> label.startsWith("stu") || label.startsWith("student"));
                policy.requireEligible(normalized);
            } else {
                ApiException rejected = catchThrowableOfType(
                        () -> policy.requireEligible(normalized), ApiException.class);
                assertThat(rejected.status()).isEqualTo(403);
                assertThat(rejected.code()).isEqualTo(ApiErrorCode.INELIGIBLE_EMAIL);
            }
        }
        assertThat(accepted).as("生成器必须真的产生过被接受的地址，否则本属性是空断言").isNotEmpty();
    }

    @Test
    void rejectsAddressesThatExceedThePublishedLengthLimits() {
        EmailPolicy policy = policy(true, "stu,student", "");
        // 每个标签都合法、只有总长越界 —— 这一条专门钉住 MAX_EMAIL_LENGTH，其它用例都先被
        // 本地部分/标签正则拦下了，杀不掉"总长检查被删掉"的变异体。
        String validLongDomain = "b".repeat(63) + "." + "b".repeat(63) + "." + "b".repeat(63)
                + "." + "c".repeat(56) + ".edu";
        assertThat("a@" + validLongDomain).hasSize(254);
        assertThat(policy.normalize("a@" + validLongDomain)).isEqualTo("a@" + validLongDomain);
        String overLongDomain = "b".repeat(63) + "." + "b".repeat(63) + "." + "b".repeat(63)
                + "." + "c".repeat(57) + ".edu";
        assertThat("a@" + overLongDomain).hasSize(255);
        ApiException boundary = catchThrowableOfType(() -> policy.normalize("a@" + overLongDomain), ApiException.class);
        assertThat(boundary).isNotNull();
        assertThat(boundary.status()).isEqualTo(400);

        for (String tooLong : new String[] {
            "a".repeat(200) + "@" + "b".repeat(60) + ".edu",
            "a".repeat(65) + "@stu.pku.edu.cn",
            "a@" + "b".repeat(64) + ".pku.edu.cn",
            "a@" + "b".repeat(63) + "." + "b".repeat(63) + "." + "b".repeat(63) + "." + "b".repeat(63) + ".edu",
        }) {
            ApiException rejected = catchThrowableOfType(() -> policy.normalize(tooLong), ApiException.class);
            assertThat(rejected).as("超长地址必须被拒绝（%d 字符）", tooLong.length()).isNotNull();
            assertThat(rejected.status()).isEqualTo(400);
        }
        assertThat(policy.normalize("a".repeat(64) + "@stu.pku.edu.cn")).hasSize(64 + 1 + 14);
    }

    @Test
    void pinsBothDirectionsOfTheEligibilityRule() {
        EmailPolicy policy = policy(true, "stu,student", "");
        for (String eligible : new String[] {
            "a@stu.pku.edu.cn", "b@student.mit.edu", "c@stu.ucl.ac.uk", "d@stu.x.edu.cn",
            "e@sub.stu.pku.edu.cn", "f@STU.PKU.EDU.CN",
        }) {
            assertThat(policy.isEligible(policy.normalize(eligible)))
                    .as("已知合格地址必须放行: %s", eligible)
                    .isTrue();
        }
        for (String ineligible : new String[] {
            "a@pku.edu.cn", "a@example.com", "a@stu.example.com", "a@x.edu", "a@stu.edu",
            "a@student.example.org", "a@ucl.ac.uk",
        }) {
            assertThat(policy.isEligible(policy.normalize(ineligible)))
                    .as("已知不合格地址必须拒绝: %s", ineligible)
                    .isFalse();
        }
        // The allowlist replaces the naming rule, and does not widen what normalize() accepts.
        EmailPolicy allowlisted = policy(true, "stu,student", "pku.edu.cn");
        assertThat(allowlisted.isEligible(allowlisted.normalize("a@pku.edu.cn"))).isTrue();
        assertThat(allowlisted.isEligible(allowlisted.normalize("a@stu.other.edu.cn"))).isFalse();
        assertThat(catchThrowableOfType(() -> allowlisted.normalize("a@not an address"), ApiException.class).status())
                .isEqualTo(400);
        // Relaxing the education requirement still requires the student label.
        EmailPolicy relaxed = policy(false, "stu,student", "");
        assertThat(relaxed.isEligible(relaxed.normalize("a@stu.example.com"))).isTrue();
        assertThat(relaxed.isEligible(relaxed.normalize("a@example.com"))).isFalse();
        // An empty prefix list falls back to the built-in student labels rather than accepting nobody.
        EmailPolicy fallback = policy(true, "", "");
        assertThat(fallback.isEligible(fallback.normalize("a@stu.pku.edu.cn"))).isTrue();
    }
}
