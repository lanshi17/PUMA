package org.puma.auth;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.assertj.core.api.Assertions.catchThrowableOfType;

import org.junit.jupiter.api.Test;
import org.puma.api.ApiException;

class EmailPolicyTest {
    private static final String SECRET = "unit-test-secret-that-is-long-enough-0001";

    private static EmailPolicy policy(String prefixes, String allowlist, boolean requireEducation) {
        return new EmailPolicy(new AuthProperties(true, SECRET, 30, requireEducation, prefixes, allowlist));
    }

    @Test
    void normalisesMailboxCaseAndSurroundingSpace() {
        EmailPolicy policy = policy("stu,student", "", true);
        assertThat(policy.normalize("  Zhang.Li@STU.PKU.EDU.CN ")).isEqualTo("zhang.li@stu.pku.edu.cn");
        assertThat(policy.isEligible("zhang.li@stu.pku.edu.cn")).isTrue();
    }

    @Test
    void acceptsOnlyStudentLabelsUnderEducationDomains() {
        EmailPolicy policy = policy("stu,student", "", true);
        assertThat(policy.isEligible("a@stu.pku.edu.cn")).isTrue();
        assertThat(policy.isEligible("a@student.uni.edu")).isTrue();
        assertThat(policy.isEligible("a@stu.ucl.ac.uk")).isTrue();
        assertThat(policy.isEligible("a@stu.edu.cn")).isTrue();
        assertThat(policy.isEligible("a@pku.edu.cn")).isFalse();
        assertThat(policy.isEligible("a@mit.edu")).isFalse();
        assertThat(policy.isEligible("a@marketing.edu.cn")).isFalse();
        assertThat(policy.isEligible("a@example.com")).isFalse();
        assertThat(policy.isEligible("a@stu.example.com")).isFalse();
    }

    @Test
    void studentLabelsAreMatchedByPrefixNotExactly() {
        // 独立验证者 D4：真实语义是**前缀**匹配（注释曾错写成 "Exact"）。想改成精确匹配的人
        // 必须先改这条测试 —— 那会收窄准入，属于策略决定而不是修 bug。
        EmailPolicy policy = policy("stu,student", "", true);
        assertThat(policy.isEligible("a@stu.pku.edu.cn")).isTrue();
        assertThat(policy.isEligible("a@student.uni.edu")).isTrue();
        assertThat(policy.isEligible("a@students.pku.edu.cn")).isTrue();
        assertThat(policy.isEligible("a@stupa.pku.edu.cn")).isTrue();
        assertThat(policy.isEligible("a@tutor.pku.edu.cn")).isFalse();
    }

    @Test
    void explicitAllowlistReplacesTheGenericNamingRule() {
        EmailPolicy policy = policy("stu", "stu.example.cn,student.example.ac.uk", true);
        assertThat(policy.isEligible("a@stu.example.cn")).isTrue();
        assertThat(policy.isEligible("a@student.example.ac.uk")).isTrue();
        assertThat(policy.isEligible("a@sub.stu.example.cn")).isTrue();
        assertThat(policy.isEligible("a@stu.pku.edu.cn")).isFalse();
    }

    @Test
    void educationRequirementCanBeRelaxedExplicitly() {
        assertThat(policy("stu", "", false).isEligible("a@stu.example.com")).isTrue();
        assertThat(policy("stu", "", false).isEligible("a@example.com")).isFalse();
    }

    @Test
    void rejectsMalformedMailboxesAsBadRequest() {
        EmailPolicy policy = policy("stu", "", true);
        for (String malformed : new String[] {
                "", "  ", "nope", "@stu.edu.cn", "a@@stu.edu.cn", "a@stu", "a@.stu.edu.cn",
                "a@stu..edu.cn", "a b@stu.edu.cn", ".a@stu.edu.cn", "a.@stu.edu.cn", "a@stu.edu.cn."}) {
            ApiException exception = catchThrowableOfType(() -> policy.normalize(malformed), ApiException.class);
            assertThat(exception).as("mailbox %s", malformed).isNotNull();
            assertThat(exception.status()).isEqualTo(400);
            assertThat(exception.code()).isEqualTo("invalid_request");
        }
        assertThatThrownBy(() -> policy.normalize("a".repeat(65) + "@stu.edu.cn"))
                .isInstanceOf(ApiException.class);
        assertThatThrownBy(() -> policy.normalize("a@" + "b".repeat(250) + ".edu.cn"))
                .isInstanceOf(ApiException.class);
    }

    @Test
    void ineligibleMailboxIsRejectedAsForbidden() {
        EmailPolicy policy = policy("stu", "", true);
        ApiException exception = catchThrowableOfType(() -> policy.requireEligible("a@pku.edu.cn"), ApiException.class);
        assertThat(exception).isNotNull();
        assertThat(exception.status()).isEqualTo(403);
        assertThat(exception.code()).isEqualTo("ineligible_email");
    }

    @Test
    void configurationValidationFailsClosed() {
        assertThatThrownBy(() -> new AuthProperties(true, "too-short", 30, true, "stu", ""))
                .isInstanceOf(IllegalArgumentException.class)
                .hasMessageContaining("PUMA_AUTH_SECRET");
        assertThatThrownBy(() -> new AuthProperties(true, null, 30, true, "stu", ""))
                .isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> new AuthProperties(true, SECRET, 0, true, "stu", ""))
                .isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> new AuthProperties(true, SECRET, 366, true, "stu", ""))
                .isInstanceOf(IllegalArgumentException.class);
        // Authentication can be switched off for a local-only run; no secret is then required.
        assertThat(new AuthProperties(false, null, 30, true, "stu", "").required()).isFalse();
    }

    @Test
    void policyFingerprintFollowsTheEligibilityRule() {
        AuthProperties strict = new AuthProperties(true, SECRET, 30, true, "stu,student", "");
        AuthProperties relaxed = new AuthProperties(true, SECRET, 30, false, "stu,student", "");
        AuthProperties allowlisted = new AuthProperties(true, SECRET, 30, true, "stu,student", "stu.example.cn");
        assertThat(strict.policyFingerprint()).hasSize(16)
                .isNotEqualTo(relaxed.policyFingerprint())
                .isNotEqualTo(allowlisted.policyFingerprint());
        assertThat(new AuthProperties(true, SECRET, 30, true, "stu,student", "").policyFingerprint())
                .isEqualTo(strict.policyFingerprint());
        // The TTL is deliberately not part of the fingerprint: extending it must not log users out.
        assertThat(new AuthProperties(true, SECRET, 7, true, "stu,student", "").policyFingerprint())
                .isEqualTo(strict.policyFingerprint());
    }
}
