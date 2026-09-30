package org.puma.auth;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.ApplicationRunner;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

/**
 * Picks the mail delivery implementation (SPEC D).
 *
 * <p>The sink bean always exists so tests and development runs can read the codes that were
 * "delivered"; which one is used is decided by {@code puma.auth.ownership.delivery}.
 */
@Configuration
public class MailConfig {
    private static final Logger LOG = LoggerFactory.getLogger(MailConfig.class);

    /**
     * 把"配出来能跑、但把凭据放在明处"的组合在启动时喊出来（第 6 轮 R6C 的保留项 1）。
     *
     * <p>这不是行为变更（默认值与前缀都没动）：`smtp-start-tls=false` 时 SMTP 的 AUTH LOGIN 与验证码在
     * 明文里走，被动嗅探就够了 —— 修好的主机名校验对此无能为力；而 `mode=code` 配 `delivery=sink` 时码
     * 根本没离开进程，属于"测试能过、生产不通"的组合。两种情况以前是静默的。
     */
    @Bean
    public ApplicationRunner ownershipStartupWarnings(OwnershipProperties properties) {
        return args -> {
            String delivery = properties.getDelivery() == null ? "" : properties.getDelivery().trim();
            boolean smtpDelivery = "smtp".equalsIgnoreCase(delivery);
            if (smtpDelivery && !properties.isSmtpStartTls()) {
                LOG.warn("puma.auth.ownership.delivery=smtp with smtp-start-tls=false: the SMTP password "
                        + "(AUTH LOGIN) and the access code travel in cleartext; enable STARTTLS or make "
                        + "sure the relay is only reachable over a trusted link");
            }
            // 判据跟着**解析结果**走，而不是跟着字面量走：mailSender() 是"非 smtp 一律回落 sink"，
            // 所以把 delivery 拼成 `smt` 或留空，实际发生的正是这条告警要覆盖的事（码没有离开进程），
            // 而按字面量判就一声不吭 —— 第 6 轮 R6D 抓到的正是这个缝。
            if (properties.codeRequired() && !smtpDelivery) {
                LOG.warn("puma.auth.ownership.mode=code with delivery={} (anything other than 'smtp' "
                        + "falls back to the in-process sink): codes never leave this process, so nobody "
                        + "can read them; set delivery=smtp for a real deployment",
                        delivery.isEmpty() ? "(empty)" : "'" + delivery + "'");
            }
        };
    }

    @Bean
    public SinkMailSender sinkMailSender(OwnershipProperties properties) {
        return new SinkMailSender(properties.isSinkLogCode());
    }

    /** Primary so that {@code MailSender} injection is unambiguous (the sink is a MailSender too). */
    @Bean
    @org.springframework.context.annotation.Primary
    public MailSender mailSender(OwnershipProperties properties, SinkMailSender sink) {
        if ("smtp".equalsIgnoreCase(properties.getDelivery() == null ? "" : properties.getDelivery().trim())) {
            return new SmtpMailSender(properties.getSmtpHost(), properties.getSmtpPort(),
                    properties.getSmtpFrom(), properties.getSmtpUsername(), properties.getSmtpPassword(),
                    properties.isSmtpStartTls(), properties.getTimeoutSeconds(),
                    properties.getSmtpTrustStore(), properties.getSmtpTrustStorePassword());
        }
        return sink;
    }
}
