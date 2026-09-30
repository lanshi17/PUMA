package org.puma.auth;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.KeyStore;
import java.util.ArrayList;
import java.util.Base64;
import java.util.Collections;
import java.util.List;
import javax.net.ssl.KeyManagerFactory;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSocket;
import javax.net.ssl.SSLSocketFactory;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.puma.api.ApiException;

/**
 * SPEC F21：STARTTLS 的**链校验 + 主机名校验**必须是两件事，且第二件以前真的缺了。
 *
 * <p>为什么要有这个类：第 6 轮独立盲测用自建 CA 给 {@code wrong.example.com} 签了一张证书，让客户端
 * 去连 {@code 127.0.0.1}，结果 TLSv1.3 握手成功、邮件完整投递 —— 因为当时只做链校验、没做
 * {@code setEndpointIdentificationAlgorithm}。后果不是"少个用例"，而是任何持有一张受信 CA 证书
 * （任意域名）且占据网络位置的人都能冒充中转，收割 {@code smtp-username}/{@code smtp-password}
 * （AUTH LOGIN）与验证码。下面三条测试把这个真实握手跑起来：
 *
 * <ol>
 *   <li>证书可信但**名字不对** → 必须 503，且服务器拿不到 AUTH/MAIL（这正是上面那个攻击）；
 *   <li>证书可信且**名字对**（IP SAN）→ 必须完整投递（正向对照，证明 (1) 不是"一律拒绝"）；
 *   <li>证书**不可信**（不在信任库里）→ 必须 503（链校验对照，证明 (2) 的通过不是没校验）。
 * </ol>
 *
 * <p>证书用 JDK 自带的 {@code keytool} 在临时目录现生成（不进仓库、不改 JVM 全局信任库：客户端通过
 * {@code smtp-trust-store} 指到临时信任库）。
 */
class SmtpMailSenderTlsTest {
    private static final String CODE = "246810";
    private static final String STORE_PASSWORD = "changeit";

    @TempDir
    Path work;

    private TlsSmtp server;

    @AfterEach
    void stopServer() {
        if (server != null) {
            server.close();
        }
    }

    @Test
    void aTrustedCertificateForTheWrongNameIsRefusedBeforeAnyCredentialIsSent() throws Exception {
        Path keystore = selfSigned("wrongname", "CN=wrong.example.com", "dns:wrong.example.com");
        Path trust = trustStoreFrom(keystore);
        server = new TlsSmtp(keystore);

        ApiException failure = exceptionOf(() -> newSmtp(trust).sendCode("zhang@stu.pku.edu.cn", CODE));

        assertThat(failure.status()).as("名字不匹配必须在握手阶段就失败").isEqualTo(503);
        assertThat(failure.code()).isEqualTo("upstream_unavailable");
        assertThat(server.awaitCommands(2)).as("握手失败的场景里，AUTH/MAIL 一步都不许发出去")
                .noneMatch(command -> command.startsWith("AUTH") || command.startsWith("MAIL")
                        || command.startsWith("RCPT") || command.startsWith("DATA"));
        assertThat(failure.getMessage()).as("错误文案不许把凭据或码带出来")
                .doesNotContain(STORE_PASSWORD, CODE, "c3Njc");
    }

    @Test
    void aTrustedCertificateForTheConnectedAddressIsAcceptedAndTheCodeIsDelivered() throws Exception {
        Path keystore = selfSigned("matching", "CN=127.0.0.1", "ip:127.0.0.1");
        Path trust = trustStoreFrom(keystore);
        server = new TlsSmtp(keystore);

        newSmtp(trust).sendCode("zhang@stu.pku.edu.cn", CODE);

        List<String> commands = server.awaitCommands(6);
        assertThat(commands).as("名字对上的场景必须走完全流程（正向对照）").containsSubsequence(
                "EHLO puma.local", "AUTH LOGIN",
                Base64.getEncoder().encodeToString("puma".getBytes(StandardCharsets.UTF_8)),
                "MAIL FROM:<puma@localhost>", "RCPT TO:<zhang@stu.pku.edu.cn>", "DATA", "QUIT");
        assertThat(String.join("\n", server.messageLines())).as("码必须真的进了 DATA").contains(CODE);
    }

    @Test
    void aCertificateOutsideTheConfiguredTrustStoreIsRefused() throws Exception {
        Path keystore = selfSigned("untrusted", "CN=127.0.0.1", "ip:127.0.0.1");
        server = new TlsSmtp(keystore);

        // 名字是对的，但客户端没有把这个自签证书放进信任库 → 链校验必须拦住。
        ApiException failure = exceptionOf(() -> newSmtp(null).sendCode("zhang@stu.pku.edu.cn", CODE));

        assertThat(failure.status()).isEqualTo(503);
        assertThat(server.awaitCommands(2)).noneMatch(command -> command.startsWith("AUTH"));
    }

    private SmtpMailSender newSmtp(Path trust) {
        return new SmtpMailSender("127.0.0.1", server.port(), "puma@localhost", "puma", "s3cret", true, 5,
                trust == null ? "" : trust.toString(), trust == null ? "" : STORE_PASSWORD);
    }

    private static ApiException exceptionOf(Runnable action) {
        try {
            action.run();
        } catch (ApiException expected) {
            return expected;
        }
        throw new AssertionError("发送本应失败，却成功了");
    }

    /** Self-signed keypair as a PKCS12 keystore, with the given subject and SAN. */
    private Path selfSigned(String alias, String dname, String san) throws Exception {
        Path keystore = work.resolve(alias + ".p12");
        keytool("-genkeypair", "-alias", alias, "-keyalg", "RSA", "-keysize", "2048",
                "-validity", "2", "-dname", dname, "-ext", "SAN=" + san, "-storetype", "PKCS12",
                "-keystore", keystore.toString(), "-storepass", STORE_PASSWORD, "-keypass", STORE_PASSWORD,
                "-noprompt");
        return keystore;
    }

    /** Trust store containing only the certificate from {@code keystore}. */
    private Path trustStoreFrom(Path keystore) throws Exception {
        Path pem = work.resolve(keystore.getFileName() + ".pem");
        keytool("-exportcert", "-alias", aliasOf(keystore), "-keystore", keystore.toString(),
                "-storepass", STORE_PASSWORD, "-rfc", "-file", pem.toString());
        Path trust = work.resolve(keystore.getFileName() + ".trust.p12");
        keytool("-importcert", "-alias", aliasOf(keystore), "-file", pem.toString(), "-storetype",
                "PKCS12", "-keystore", trust.toString(), "-storepass", STORE_PASSWORD, "-noprompt");
        return trust;
    }

    private static String aliasOf(Path keystore) {
        return keystore.getFileName().toString().replace(".p12", "");
    }

    private void keytool(String... arguments) throws Exception {
        List<String> command = new ArrayList<>();
        command.add(Path.of(System.getProperty("java.home"), "bin", "keytool").toString());
        Collections.addAll(command, arguments);
        Process process = new ProcessBuilder(command).redirectErrorStream(true).start();
        String output = new String(process.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
        assertThat(process.waitFor()).as("keytool %s 失败：%s", String.join(" ", arguments), output)
                .isZero();
    }

    /**
     * Minimal SMTP server that greets in cleartext, then really upgrades the connection with
     * STARTTLS using the given key material. Records whether the TLS handshake ever completed.
     */
    private static final class TlsSmtp implements AutoCloseable {
        private final ServerSocket socket;
        private final SSLContext context;
        private final List<String> commands = Collections.synchronizedList(new ArrayList<>());
        private final List<String> message = Collections.synchronizedList(new ArrayList<>());
        private final Thread thread;

        TlsSmtp(Path keystore) throws Exception {
            KeyStore store = KeyStore.getInstance("PKCS12");
            try (var in = Files.newInputStream(keystore)) {
                store.load(in, STORE_PASSWORD.toCharArray());
            }
            KeyManagerFactory managers =
                    KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm());
            managers.init(store, STORE_PASSWORD.toCharArray());
            this.context = SSLContext.getInstance("TLS");
            context.init(managers.getKeyManagers(), null, null);
            this.socket = new ServerSocket(0, 1, InetAddress.getByName("127.0.0.1"));
            this.thread = new Thread(this::serve, "tls-smtp");
            thread.setDaemon(true);
            thread.start();
        }

        int port() {
            return socket.getLocalPort();
        }

        List<String> awaitCommands(int minimum) throws InterruptedException {
            for (int attempt = 0; attempt < 300 && commands.size() < minimum; attempt++) {
                Thread.sleep(10);
            }
            return List.copyOf(commands);
        }

        List<String> messageLines() {
            return List.copyOf(message);
        }

        /**
         * 与真实客户端一致的两段式：明文的 EHLO/STARTTLS 走第一条连接，客户端随后**关掉它**并另开一条
         * 连接做真正的 TLS 握手（这正是 STARTTLS 的语义，也是第一版桩卡死的原因 —— 它想在第一条连接上
         * 原地升级，于是谁也没去 accept 第二条，两边一起等到超时）。
         */
        private void serve() {
            try {
                try (Socket plain = socket.accept()) {
                    BufferedReader in = new BufferedReader(
                            new InputStreamReader(plain.getInputStream(), StandardCharsets.UTF_8));
                    BufferedWriter out = new BufferedWriter(
                            new OutputStreamWriter(plain.getOutputStream(), StandardCharsets.UTF_8));
                    out.write("220 fake ESMTP ready\r\n");
                    out.flush();
                    String line;
                    while ((line = in.readLine()) != null) {
                        commands.add(line);
                        if (line.startsWith("EHLO")) {
                            reply(out, "250-fake\r\n250 STARTTLS");
                        } else if (line.startsWith("STARTTLS")) {
                            reply(out, "220 go ahead");
                            break;
                        } else {
                            reply(out, "250 ok");
                        }
                    }
                }
                try (Socket second = socket.accept();
                        SSLSocket tls = (SSLSocket) context.getSocketFactory()
                                .createSocket(second, null, second.getPort(), true)) {
                    tls.setUseClientMode(false);
                    tls.startHandshake();
                    converse(tls);
                }
            } catch (Exception ignored) {
                // 握手被拒 / 客户端提前断开，都是这些用例的正常形态（名字不符时客户端会先失败）。
            }
        }

        private void converse(SSLSocket tls) throws IOException {
            BufferedReader in = new BufferedReader(
                    new InputStreamReader(tls.getInputStream(), StandardCharsets.UTF_8));
            BufferedWriter out = new BufferedWriter(
                    new OutputStreamWriter(tls.getOutputStream(), StandardCharsets.UTF_8));
            String line;
            boolean inData = false;
            int authStep = 0;
            while ((line = in.readLine()) != null) {
                if (inData) {
                    if (".".equals(line)) {
                        inData = false;
                        reply(out, "250 queued as 42");
                    } else {
                        message.add(line);
                    }
                    continue;
                }
                commands.add(line);
                if (line.startsWith("EHLO")) {
                    reply(out, "250 ok");
                } else if (line.startsWith("AUTH")) {
                    authStep = 1;
                    reply(out, "334 VXNlcm5hbWU6");
                } else if (authStep == 1) {
                    authStep = 2;
                    reply(out, "334 UGFzc3dvcmQ6");
                } else if (authStep == 2) {
                    authStep = 3;
                    reply(out, "235 authenticated");
                } else if (line.startsWith("DATA")) {
                    inData = true;
                    reply(out, "354 send data");
                } else if (line.startsWith("QUIT")) {
                    reply(out, "221 bye");
                    return;
                } else {
                    reply(out, "250 ok");
                }
            }
        }

        private static void reply(BufferedWriter out, String text) throws IOException {
            out.write(text + "\r\n");
            out.flush();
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
