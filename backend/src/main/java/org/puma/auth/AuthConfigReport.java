package org.puma.auth;

import java.util.Locale;
import java.util.Map;
import java.util.TreeMap;
import java.util.regex.Pattern;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.ApplicationRunner;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.env.ConfigurableEnvironment;
import org.springframework.core.env.EnumerablePropertySource;
import org.springframework.core.env.Environment;
import org.springframework.core.env.PropertySource;

/**
 * 启动时把 {@code puma.auth.*} 的**生效值**和**环境里声明的键**各打一行（第 6 轮 R6F 的保留项）。
 *
 * <p>R6F 抓到的是：环境变量**键名**写错（例如 {@code PUMA_AUTH_OWNERSHIP_MOED=code}）时，Spring 只是
 * 把它当成一个没人用的属性，程序照常启动、照常按默认值工作，日志里一个字都没有 —— 上一轮修掉的
 * {@code mode} / {@code delivery} 闭集校验管不到这种情况：值根本没送到属性上。逐个键去猜拼写不可能的
 * 变体不是办法，所以这里换一个零维护的判据：**把实际生效的值和实际声明的键并排放出来**，让"我想配
 * {@code code}，日志里却是 {@code mode=off}"这种落差一眼可辨。
 *
 * <p>两条线的分工：生效值来自**已绑定**的 {@code @ConfigurationProperties} 对象（代码真正会用的东西，
 * 与运行方式无关）；已声明键来自 {@link Environment} 的各个属性源（操作者自己写的拼写，包含整个
 * {@code PUMA_AUTH_*}/{@code puma.auth.*} 命名空间，所以拼错的键也会出现）。这不是校验、也不改变启动
 * 结果：本类只读不写，不认识的值该由 {@link OwnershipProperties#rejectUnknownMode()} 去拒（fail-fast），
 * 该由 {@code MailConfig} 去打 WARN。
 *
 * <p>凭据一律只报 {@code (set)} / {@code (unset)} / {@code (empty)}，不报长度、不报内容。
 */
@Configuration
public class AuthConfigReport {
    private static final Logger LOG = LoggerFactory.getLogger(AuthConfigReport.class);

    /** 命名空间前缀（小写点分形式）。 */
    static final String PREFIX = "puma.auth.";

    /** 名字里带这些词的值不进日志，只报是否设置。 */
    private static final Pattern SENSITIVE =
            Pattern.compile(".*(secret|password|credential|api[-.]?key).*");

    @Bean
    public ApplicationRunner authConfigReportRunner(Environment environment, AuthProperties auth,
            OwnershipProperties ownership, RevocationProperties revocation) {
        return args -> {
            LOG.info("puma.auth effective configuration: {}", effective(auth, ownership, revocation));
            LOG.info("puma.auth keys declared in the environment: {} (compare the two lines: a key that "
                    + "shows up here but changes nothing above is misspelled)", declared(environment));
        };
    }

    /** 代码真正会用到的值；键名与 {@code application.yml} 里的写法一致，方便与声明行对照。 */
    static String effective(AuthProperties auth, OwnershipProperties ownership,
            RevocationProperties revocation) {
        StringBuilder text = new StringBuilder();
        append(text, "required", auth.required());
        append(text, "secret", auth.secret());
        append(text, "token-ttl-days", auth.tokenTtlDays());
        append(text, "require-education-domain", auth.requireEducationDomain());
        append(text, "student-label-prefixes", auth.studentLabelPrefixes());
        append(text, "allowed-email-domains", auth.allowedEmailDomains());
        append(text, "revocation-enabled", revocation.isRevocationEnabled());
        append(text, "ownership.mode", ownership.getMode());
        append(text, "ownership.delivery", ownership.getDelivery());
        append(text, "ownership.code-ttl-minutes", ownership.getCodeTtlMinutes());
        append(text, "ownership.max-attempts", ownership.getMaxAttempts());
        append(text, "ownership.max-challenges-per-window", ownership.getMaxChallengesPerWindow());
        append(text, "ownership.window-minutes", ownership.getWindowMinutes());
        append(text, "ownership.smtp-host", ownership.getSmtpHost());
        append(text, "ownership.smtp-port", ownership.getSmtpPort());
        append(text, "ownership.smtp-from", ownership.getSmtpFrom());
        append(text, "ownership.smtp-username", ownership.getSmtpUsername());
        append(text, "ownership.smtp-password", ownership.getSmtpPassword());
        append(text, "ownership.smtp-start-tls", ownership.isSmtpStartTls());
        append(text, "ownership.smtp-trust-store", ownership.getSmtpTrustStore());
        append(text, "ownership.smtp-trust-store-password", ownership.getSmtpTrustStorePassword());
        append(text, "ownership.sink-log-code", ownership.isSinkLogCode());
        append(text, "ownership.timeout-seconds", ownership.getTimeoutSeconds());
        return text.toString();
    }

    /** 环境里写下的键（保留操作者自己的拼写，例如大写下划线的环境变量），值同样脱敏。 */
    static String declared(Environment environment) {
        Map<String, String> found = new TreeMap<>();
        if (environment instanceof ConfigurableEnvironment configurable) {
            for (PropertySource<?> source : configurable.getPropertySources()) {
                if (!(source instanceof EnumerablePropertySource<?> enumerable)) {
                    continue;
                }
                for (String name : enumerable.getPropertyNames()) {
                    if (belongsToNamespace(name)) {
                        found.putIfAbsent(name, environment.getProperty(name));
                    }
                }
            }
        }
        if (found.isEmpty()) {
            return "(none)";
        }
        StringBuilder text = new StringBuilder();
        found.forEach((name, value) -> {
            if (text.length() > 0) {
                text.append(", ");
            }
            text.append(name).append('=').append(mask(name, value));
        });
        return text.toString();
    }

    /**
     * 环境变量是 {@code PUMA_AUTH_OWNERSHIP_MODE}，配置文件里是 {@code puma.auth.ownership.mode}：
     * 两种写法都算命名空间内的键，所以先把下划线当分隔符（Spring 的 relaxed binding 就是这么认的），
     * 再比前缀。这样拼错的环境变量也会出现在日志里，而不是被前缀过滤掉。
     */
    static boolean belongsToNamespace(String name) {
        return name.toLowerCase(Locale.ROOT).replace('_', '.').startsWith(PREFIX);
    }

    static boolean sensitive(String name) {
        return SENSITIVE.matcher(name.toLowerCase(Locale.ROOT)).matches();
    }

    static String mask(String name, String value) {
        if (sensitive(name)) {
            if (value == null) {
                return "(unset)";
            }
            return value.isBlank() ? "(empty)" : "(set)";
        }
        return describe(value);
    }

    private static void append(StringBuilder text, String name, Object value) {
        if (text.length() > 0) {
            text.append(", ");
        }
        text.append(name).append('=');
        if (sensitive(name)) {
            text.append(mask(name, value == null ? null : String.valueOf(value)));
        } else if (value instanceof Boolean || value instanceof Number) {
            text.append(value);
        } else {
            text.append(describe(value == null ? null : String.valueOf(value)));
        }
    }

    private static String describe(String value) {
        if (value == null) {
            return "(unset)";
        }
        return value.isBlank() ? "(empty)" : escapeControlCharacters(value);
    }

    /**
     * 值里的控制字符会把一行日志劈成两行 —— 等于让配环境变量的人往日志里插整行文本（第 7 轮复验实测：
     * 一个带 {@code \n} 的 `student-label-prefixes` 让 marker 落在物理行首）。所以一律转义后再打。
     * 注意这只处理"会被打印的值"：名字像凭据的键根本不打印值，所以不需要走这里。
     */
    static String escapeControlCharacters(String value) {
        StringBuilder text = new StringBuilder(value.length());
        for (int index = 0; index < value.length(); index++) {
            char character = value.charAt(index);
            switch (character) {
                case '\r' -> text.append("\\r");
                case '\n' -> text.append("\\n");
                case '\t' -> text.append("\\t");
                default -> {
                    if (character < 0x20 || character == 0x7f) {
                        text.append(String.format("\\u%04x", (int) character));
                    } else {
                        text.append(character);
                    }
                }
            }
        }
        return text.toString();
    }
}
