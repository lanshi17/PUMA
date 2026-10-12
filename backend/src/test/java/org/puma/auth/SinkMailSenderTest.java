package org.puma.auth;

import static org.assertj.core.api.Assertions.assertThat;

import ch.qos.logback.classic.Logger;
import ch.qos.logback.classic.spi.ILoggingEvent;
import ch.qos.logback.core.read.ListAppender;
import org.junit.jupiter.api.Test;
import org.slf4j.LoggerFactory;

/**
 * SPEC S25 / F18：码不落明文 —— 库里、响应里、**日志里**都不落。
 *
 * <p>为什么要单独立一条：第 6 轮独立盲测指出，默认投递实现 {@code SinkMailSender} 当时把明文码写进
 * INFO 日志（它一次运行里数到 11 处），而 {@code delivery} 的默认值就是 {@code sink} —— 于是"日志不含码"
 * 只写在 SPEC 里，代码里并没有做到，断言它的测试也只看库与响应。现在默认不再打码，并且这里用一条
 * **反向对照**证明这条断言不是空转（开关打开时，日志里必须真的出现码）。
 */
class SinkMailSenderTest {
    private static final String CODE = "531642";

    @Test
    void thePlaintextCodeStaysOutOfTheLogByDefault() {
        ListAppender<ILoggingEvent> captured = capture();

        SinkMailSender sink = new SinkMailSender();
        sink.sendCode("zhang@stu.pku.edu.cn", CODE);

        assertThat(logText(captured)).as("默认配置下日志里不许出现明文码").doesNotContain(CODE);
        assertThat(sink.lastCodeFor("zhang@stu.pku.edu.cn"))
                .as("码仍然留在内存里给测试/开发者用，只是不进日志").isEqualTo(CODE);
    }

    @Test
    void theDebugFlagIsWhatMakesTheCodeVisibleSoTheAssertionIsNotVacuous() {
        ListAppender<ILoggingEvent> captured = capture();

        new SinkMailSender(true).sendCode("zhang@stu.pku.edu.cn", CODE);

        assertThat(logText(captured)).as("开了 sink-log-code 就必须真的打出码（反向对照）").contains(CODE);
    }

    private static ListAppender<ILoggingEvent> capture() {
        ListAppender<ILoggingEvent> appender = new ListAppender<>();
        appender.start();
        Logger logger = (Logger) LoggerFactory.getLogger(SinkMailSender.class);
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
