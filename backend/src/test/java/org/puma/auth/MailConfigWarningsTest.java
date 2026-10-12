package org.puma.auth;

import static org.assertj.core.api.Assertions.assertThat;

import ch.qos.logback.classic.Logger;
import ch.qos.logback.classic.spi.ILoggingEvent;
import ch.qos.logback.core.read.ListAppender;
import org.junit.jupiter.api.Test;
import org.slf4j.LoggerFactory;

/**
 * 第 6 轮 R6C 保留项 1：把"能跑但把凭据放在明处"的组合在启动时喊出来。
 *
 * <p>两条 WARN 的对象都是**默认允许**的配置，所以它们不是行为变更，只是把静默变可见：
 * {@code delivery=smtp} + {@code smtp-start-tls=false}（AUTH LOGIN 与验证码走明文，被动嗅探即可）；
 * {@code mode=code} + {@code delivery=sink}（码根本没离开进程）。两个"安全/默认"组合必须**不**报警，
 * 否则日志会变成噪音，运维就会把这两条一起忽略 —— 这是反向对照存在的理由。
 */
class MailConfigWarningsTest {

    @Test
    void plaintextSmtpIsCalledOut() throws Exception {
        ListAppender<ILoggingEvent> captured = capture();
        OwnershipProperties properties = properties("code", "smtp");
        properties.setSmtpStartTls(false);

        new MailConfig().ownershipStartupWarnings(properties).run(null);

        assertThat(logText(captured)).contains("cleartext");
    }

    @Test
    void plaintextSmtpWarningIsSilentOnceStartTlsIsOn() throws Exception {
        ListAppender<ILoggingEvent> captured = capture();
        OwnershipProperties properties = properties("code", "smtp");
        properties.setSmtpStartTls(true);

        new MailConfig().ownershipStartupWarnings(properties).run(null);

        assertThat(logText(captured)).doesNotContain("cleartext");
    }

    @Test
    void theDevelopmentSinkInCodeModeIsCalledOut() throws Exception {
        ListAppender<ILoggingEvent> captured = capture();

        new MailConfig().ownershipStartupWarnings(properties("code", "sink")).run(null);

        assertThat(logText(captured)).contains("never leave this process");
    }

    @Test
    void anUnrecognisedOrEmptyDeliveryIsCalledOutTooBecauseItAlsoFallsBackToTheSink() throws Exception {
        ListAppender<ILoggingEvent> captured = capture();

        new MailConfig().ownershipStartupWarnings(properties("code", "smt")).run(null);

        assertThat(logText(captured)).as("拼错的值同样回落到 sink，必须同样报警（R6D 的保留项）")
                .contains("never leave this process");

        ListAppender<ILoggingEvent> empty = capture();
        OwnershipProperties blank = properties("code", "sink");
        blank.setDelivery("");
        new MailConfig().ownershipStartupWarnings(blank).run(null);
        assertThat(logText(empty)).contains("never leave this process");
    }

    @Test
    void theDefaultDevelopmentCombinationStaysQuiet() throws Exception {
        ListAppender<ILoggingEvent> captured = capture();

        new MailConfig().ownershipStartupWarnings(properties("off", "sink")).run(null);

        assertThat(logText(captured)).isEmpty();
    }

    private static OwnershipProperties properties(String mode, String delivery) {
        OwnershipProperties properties = new OwnershipProperties();
        properties.setMode(mode);
        properties.setDelivery(delivery);
        return properties;
    }

    private static ListAppender<ILoggingEvent> capture() {
        ListAppender<ILoggingEvent> appender = new ListAppender<>();
        appender.start();
        Logger logger = (Logger) LoggerFactory.getLogger(MailConfig.class);
        // 先卸掉上一次留下的 appender：否则同一个 JVM 里跑多个用例时它们会越挂越多。
        logger.detachAndStopAllAppenders();
        logger.addAppender(appender);
        return appender;
    }

    private static String logText(ListAppender<ILoggingEvent> captured) {
        StringBuilder text = new StringBuilder();
        for (ILoggingEvent event : captured.list) {
            text.append(event.getFormattedMessage()).append('\n');
        }
        return text.toString();
    }
}
