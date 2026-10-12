package org.puma.auth;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Iterator;
import java.util.List;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.puma.api.ApiException;

/**
 * SPEC S27/S28 / F21：手写 SMTP 客户端的"说过的话"和"失败的方式"。
 *
 * <p>为什么要有假服务器：真依赖一个外部 SMTP 才能测的话，这条护甲平时就是哑的；而假服务器能逐条
 * 断言命令序列、断言 DATA 里的收件人与验证码、并制造 5xx / 不回应 / 端口关闭三种失败。
 *
 * <p>**覆盖边界**（如实记账）：真实 TLS 握手、信任链与**主机名校验**由
 * {@link SmtpMailSenderTlsTest} 用现生成的证书跑真握手；这个类里只有
 * "请求了 STARTTLS 而服务器不支持时必须失败"这一条；AUTH LOGIN 只验证了 base64 负载正确。
 */
class SmtpMailSenderTest {
    private static final String CODE = "135790";

    private FakeSmtp server;

    @AfterEach
    void stopServer() {
        if (server != null) {
            server.close();
        }
    }

    @Test
    void speaksTheExpectedProtocolAndPutsTheCodeInTheMessage() throws Exception {
        server = new FakeSmtp(List.of("250-fake greets you\r\n250 SIZE 1024", "250 sender ok",
                "250 recipient ok", "354 send data", "250 queued as 42", "221 bye"));

        new SmtpMailSender("127.0.0.1", server.port(), "puma@localhost", "", "", false, 5)
                .sendCode("zhang@stu.pku.edu.cn", CODE);

        List<String> commands = server.awaitCommands(5);
        assertThat(commands).as("命令序列必须完整且有序").containsSubsequence(
                "EHLO puma.local", "MAIL FROM:<puma@localhost>", "RCPT TO:<zhang@stu.pku.edu.cn>", "DATA", "QUIT");
        String message = String.join("\n", server.messageLines());
        assertThat(message).contains("To: zhang@stu.pku.edu.cn", "Subject:", CODE);
    }

    @Test
    void authenticatesWithBase64CredentialsWhenConfigured() throws Exception {
        server = new FakeSmtp(List.of("250 fake", "334 VXNlcm5hbWU6", "334 UGFzc3dvcmQ6", "235 authenticated",
                "250 sender ok", "250 recipient ok", "354 go", "250 queued", "221 bye"));

        new SmtpMailSender("127.0.0.1", server.port(), "puma@localhost", "puma", "s3cret", false, 5)
                .sendCode("zhang@stu.pku.edu.cn", CODE);

        List<String> commands = server.awaitCommands(6);
        assertThat(commands).contains("AUTH LOGIN",
                java.util.Base64.getEncoder().encodeToString("puma".getBytes(StandardCharsets.UTF_8)),
                java.util.Base64.getEncoder().encodeToString("s3cret".getBytes(StandardCharsets.UTF_8)));
    }

    @Test
    void aRejectedRecipientIsAFailureAndTheCodeIsNotEchoedInTheError() throws Exception {
        server = new FakeSmtp(List.of("250 fake", "250 sender ok", "550 no such user", "221 bye"));

        ApiException failure = exceptionOf(() -> new SmtpMailSender(
                "127.0.0.1", server.port(), "puma@localhost", "", "", false, 5)
                .sendCode("zhang@stu.pku.edu.cn", CODE));
        assertThat(failure.status()).isEqualTo(503);
        assertThat(failure).hasMessageContaining("550").hasMessageNotContaining(CODE);
    }

    @Test
    void startTlsIsRequiredWhenConfiguredAndNeverFallsBackToPlaintext() throws Exception {
        server = new FakeSmtp(List.of("250 fake", "502 STARTTLS not supported", "221 bye"));

        assertThat(statusOf(() -> new SmtpMailSender("127.0.0.1", server.port(), "puma@localhost", "", "", true, 5)
                .sendCode("zhang@stu.pku.edu.cn", CODE))).isEqualTo(503);
        assertThat(server.awaitCommands(2)).as("失败前不得继续明文投递").doesNotContain("MAIL FROM:<puma@localhost>");
    }

    @Test
    void crlfInjectionInAnyAddressIsRefusedBeforeConnecting() throws Exception {
        SmtpMailSender sender = new SmtpMailSender("127.0.0.1", 9, "puma@localhost", "", "", false, 1);
        assertThat(statusOf(() -> sender.sendCode(
                "victim@stu.pku.edu.cn\r\nBcc: attacker@evil.example", CODE))).isEqualTo(503);
        assertThat(statusOf(() -> new SmtpMailSender("127.0.0.1", 9, "puma@localhost\r\nX-Evil: 1", "", "", false, 1)
                .sendCode("victim@stu.pku.edu.cn", CODE))).isEqualTo(503);
    }

    @Test
    void aSilentServerFailsWithinTheConfiguredTimeout() throws Exception {
        server = new FakeSmtp(List.of(), true);
        long startedAt = System.nanoTime();

        assertThat(statusOf(() -> new SmtpMailSender("127.0.0.1", server.port(), "puma@localhost", "", "", false, 1)
                .sendCode("zhang@stu.pku.edu.cn", CODE))).isEqualTo(503);

        assertThat(Duration.ofNanos(System.nanoTime() - startedAt)).as("必须是有界失败，不能悬挂")
                .isLessThan(Duration.ofSeconds(10));
    }

    @Test
    void aClosedPortFailsFast() throws Exception {
        server = new FakeSmtp(List.of());
        int closed = server.port();
        server.close();
        server = null;

        assertThat(statusOf(() -> new SmtpMailSender("127.0.0.1", closed, "puma@localhost", "", "", false, 1)
                .sendCode("zhang@stu.pku.edu.cn", CODE))).isEqualTo(503);
    }

    /** Runs the sender and returns the {@link ApiException} it must throw. */
    private static ApiException exceptionOf(Runnable action) {
        try {
            action.run();
        } catch (ApiException expected) {
            return expected;
        }
        throw new AssertionError("发送本应失败，却成功了");
    }

    /** Runs the sender and returns the status of the {@link ApiException} it must throw. */
    private static int statusOf(Runnable action) {
        try {
            action.run();
        } catch (ApiException expected) {
            return expected.status();
        }
        throw new AssertionError("发送本应失败，却成功了");
    }

    /** Minimal scripted SMTP server: one connection, replies from a plan, captures what it heard. */
    private static final class FakeSmtp implements AutoCloseable {
        private final ServerSocket socket;
        private final List<String> commands = Collections.synchronizedList(new ArrayList<>());
        private final List<String> message = Collections.synchronizedList(new ArrayList<>());
        private final Thread thread;

        FakeSmtp(List<String> plan) throws IOException {
            this(plan, false);
        }

        FakeSmtp(List<String> plan, boolean silent) throws IOException {
            this.socket = new ServerSocket(0, 1, InetAddress.getByName("127.0.0.1"));
            this.thread = new Thread(() -> serve(plan, silent), "fake-smtp");
            this.thread.setDaemon(true);
            this.thread.start();
        }

        int port() {
            return socket.getLocalPort();
        }

        List<String> awaitCommands(int minimum) throws InterruptedException {
            for (int attempt = 0; attempt < 200 && commands.size() < minimum; attempt++) {
                Thread.sleep(10);
            }
            return List.copyOf(commands);
        }

        List<String> messageLines() {
            return List.copyOf(message);
        }

        private void serve(List<String> plan, boolean silent) {
            try (Socket client = socket.accept()) {
                if (silent) {
                    Thread.sleep(TimeUnit.SECONDS.toMillis(5));
                    return;
                }
                BufferedReader in = new BufferedReader(
                        new InputStreamReader(client.getInputStream(), StandardCharsets.UTF_8));
                BufferedWriter out = new BufferedWriter(
                        new OutputStreamWriter(client.getOutputStream(), StandardCharsets.UTF_8));
                out.write("220 fake ESMTP ready\r\n");
                out.flush();
                Iterator<String> replies = plan.iterator();
                boolean inData = false;
                String line;
                while ((line = in.readLine()) != null) {
                    if (inData) {
                        if (".".equals(line)) {
                            inData = false;
                            reply(out, replies);
                        } else {
                            message.add(line);
                        }
                        continue;
                    }
                    commands.add(line);
                    if (line.startsWith("DATA")) {
                        inData = true;
                        reply(out, replies);
                    } else if (line.startsWith("QUIT")) {
                        reply(out, replies);
                        return;
                    } else {
                        reply(out, replies);
                    }
                }
            } catch (Exception ignored) {
                // 客户端提前断开（含超时用例）是这些测试的正常形态之一。
            }
        }

        private static void reply(BufferedWriter out, Iterator<String> replies) throws IOException {
            if (replies.hasNext()) {
                String next = replies.next();
                // 真实 SMTP 回复以 CRLF 结束；少了它，客户端会一直等行尾（这个坑第一次就踩了）。
                out.write(next.endsWith("\r\n") ? next : next + "\r\n");
                out.flush();
            }
        }

        @Override
        public void close() {
            try {
                socket.close();
            } catch (IOException ignored) {
                // 关闭失败不影响断言。
            }
        }
    }
}
