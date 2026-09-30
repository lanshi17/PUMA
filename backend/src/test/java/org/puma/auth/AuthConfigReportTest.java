package org.puma.auth;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.core.env.MapPropertySource;
import org.springframework.core.env.StandardEnvironment;

/**
 * 第 6 轮 R6F 保留项：键名拼错时，日志要能把"我想配的值"和"实际生效的值"摆在一起。
 *
 * <p>这些测试盯的是**日志内容**，不是启动结果：本类不校验、不拦截，拼错的键依旧只是一个没人用的属性；
 * 变的是它现在会出现在启动日志里，而不是无声无息。
 */
class AuthConfigReportTest {
    private static final String SECRET = "unit-test-secret-value-that-must-never-be-logged";

    private static AuthProperties auth() {
        return new AuthProperties(true, SECRET, 30, true, "stu,student", "");
    }

    @Test
    void effectiveConfigurationListsBoundValuesAndMasksCredentials() {
        OwnershipProperties ownership = new OwnershipProperties();
        ownership.setMode("code");
        ownership.setDelivery("smtp");
        ownership.setSmtpHost("mail.example.edu");
        ownership.setSmtpUsername("puma-bot");
        ownership.setSmtpPassword(SECRET);
        ownership.setSmtpTrustStorePassword(SECRET);
        ownership.setSmtpStartTls(true);

        String line = AuthConfigReport.effective(auth(), ownership, new RevocationProperties());

        assertThat(line).contains("mode=code", "delivery=smtp", "smtp-host=mail.example.edu",
                "smtp-username=puma-bot", "smtp-start-tls=true", "token-ttl-days=30",
                "revocation-enabled=true", "secret=(set)", "smtp-password=(set)",
                "smtp-trust-store-password=(set)");
        assertThat(line).doesNotContain(SECRET);
    }

    @Test
    void unsetAndBlankValuesAreNamedInsteadOfPrintedAsNothing() {
        OwnershipProperties ownership = new OwnershipProperties();
        ownership.setSmtpHost("");
        ownership.setSmtpTrustStore(null);
        AuthProperties open = new AuthProperties(false, "", 30, true, "stu", "");

        String line = AuthConfigReport.effective(open, ownership, new RevocationProperties());

        assertThat(line).contains("required=false", "secret=(empty)",
                "allowed-email-domains=(empty)", "smtp-host=(empty)",
                "smtp-trust-store=(unset)");
    }

    @Test
    void misspelledKeyAppearsInTheDeclaredLineWhileTheEffectiveValueStaysDefault() {
        StandardEnvironment environment = new StandardEnvironment();
        environment.getPropertySources().addFirst(new MapPropertySource("test", Map.of(
                "PUMA_AUTH_OWNERSHIP_MOED", "code",
                "PUMA_AUTH_SECRET", SECRET,
                "PUMA_DATA_DIR", "/tmp/ignored")));

        String declared = AuthConfigReport.declared(environment);
        String effective = AuthConfigReport.effective(auth(), new OwnershipProperties(),
                new RevocationProperties());

        // 声明的键按操作者自己的拼写出现，并且照样脱敏；无关命名空间不进日志。
        assertThat(declared).contains("PUMA_AUTH_OWNERSHIP_MOED=code", "PUMA_AUTH_SECRET=(set)")
                .doesNotContain(SECRET, "PUMA_DATA_DIR");
        // 生效值仍是默认的 off —— 两行并排就能看出"配了没生效"。
        assertThat(effective).contains("ownership.mode=off");
    }

    @Test
    void configurationFileSpellingIsRecognisedToo() {
        StandardEnvironment environment = new StandardEnvironment();
        environment.getPropertySources().addFirst(new MapPropertySource("test", Map.of(
                "puma.auth.ownership.mode", "code",
                "puma.auth.ownership.smtp-password", SECRET)));

        String declared = AuthConfigReport.declared(environment);

        assertThat(declared).contains("puma.auth.ownership.mode=code",
                "puma.auth.ownership.smtp-password=(set)");
        assertThat(declared).doesNotContain(SECRET);
    }

    @Test
    void emptyEnvironmentSaysNoneInsteadOfAnEmptyLine() {
        StandardEnvironment environment = new StandardEnvironment();
        environment.getPropertySources().remove(StandardEnvironment.SYSTEM_ENVIRONMENT_PROPERTY_SOURCE_NAME);
        environment.getPropertySources().remove(StandardEnvironment.SYSTEM_PROPERTIES_PROPERTY_SOURCE_NAME);

        assertThat(AuthConfigReport.declared(environment)).isEqualTo("(none)");
    }

    @Test
    void controlCharactersInAValueCannotForgeALogLine() {
        // 第 7 轮复验实测：一个带换行的值会让 marker 落在物理行首，等于往日志里插整行文本。
        OwnershipProperties ownership = new OwnershipProperties();
        ownership.setSmtpFrom("puma@example.edu\nFAKE-INJECTED-LOG-LINE=1");
        ownership.setSmtpHost("smtp://user:pass@host\tTAB-MARKER");

        String line = AuthConfigReport.effective(auth(), ownership, new RevocationProperties());

        assertThat(line).doesNotContain("\n", "\r");
        assertThat(line).contains("puma@example.edu\\nFAKE-INJECTED-LOG-LINE=1");
        assertThat(line).contains("\\tTAB-MARKER");
        assertThat(AuthConfigReport.escapeControlCharacters("a\u0007b")).isEqualTo("a\\u0007b");
    }

    @Test
    void declaredValuesAreEscapedTooSoEnvironmentVariablesCannotBreakTheLine() {
        StandardEnvironment environment = new StandardEnvironment();
        environment.getPropertySources().addFirst(new MapPropertySource("test", Map.of(
                "PUMA_AUTH_STUDENT_LABEL_PREFIXES", "stu\nFAKE-INJECTED-LOG-LINE=1")));

        String declared = AuthConfigReport.declared(environment);

        assertThat(declared).doesNotContain("\n");
        assertThat(declared).contains("stu\\nFAKE-INJECTED-LOG-LINE=1");
    }

    @Test
    void valuesOfKeysNotNamedLikeCredentialsArePrintedAsIs() {
        // 特征化"按名字判"的**后果**（R7 的边界 A）：名字里没有 secret/password/apikey 的键，
        // 值原样进日志 —— 把凭据放进 SMTP_USERNAME 这类键就等于自己把它打印出来。这是刻意的设计
        // （见 EVIDENCE 18.3），用一条用例把它钉住，免得哪天被当成 bug "顺手修"成静默打码。
        OwnershipProperties ownership = new OwnershipProperties();
        ownership.setSmtpUsername("not-a-credential-but-printed");
        ownership.setSmtpTrustStore("/etc/puma/store.p12");
        ownership.setSmtpPassword(SECRET);

        String line = AuthConfigReport.effective(auth(), ownership, new RevocationProperties());

        assertThat(line).contains("smtp-username=not-a-credential-but-printed",
                "smtp-trust-store=/etc/puma/store.p12");
        assertThat(line).contains("smtp-password=(set)").doesNotContain(SECRET);
    }

    @Test
    void sensitiveNamesAreDecidedByTheNameNotTheValue() {
        assertThat(AuthConfigReport.sensitive("secret")).isTrue();
        assertThat(AuthConfigReport.sensitive("PUMA_AUTH_OWNERSHIP_SMTP_PASSWORD")).isTrue();
        assertThat(AuthConfigReport.sensitive("puma.auth.ownership.smtp-trust-store-password")).isTrue();
        assertThat(AuthConfigReport.sensitive("puma.some.apikey")).isTrue();
        assertThat(AuthConfigReport.sensitive("token-ttl-days")).isFalse();
        assertThat(AuthConfigReport.sensitive("ownership.smtp-username")).isFalse();
        assertThat(AuthConfigReport.sensitive("allowed-email-domains")).isFalse();
    }
}
