package org.puma.auth;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.net.ServerSocket;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;

/**
 * SPEC S24 / F19：**投递失败必须让整个挑战失败**。
 *
 * <p>这里刻意用真的 `SmtpMailSender` 打一个没人监听的端口，而不是塞一个假 sender：要验证的正是
 * "邮件根本没发出去时，那枚验证码不能还活着"。测试同时断言挑战表是空的，所以即便有人猜中码也换不到
 * 令牌——"一律拒绝"和"一律通过"都在射程内。
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT, properties = {
        "spring.datasource.url=jdbc:h2:mem:puma-ownership-smtp-down;DB_CLOSE_DELAY=-1",
        "spring.jpa.hibernate.ddl-auto=create-drop",
        "puma.pipeline-timeout-seconds=1",
        "puma.auth.required=true", "puma.auth.secret=ownership-smtp-down-secret-000001",
        "puma.auth.ownership.mode=code",
        "puma.auth.ownership.delivery=smtp",
        "puma.auth.ownership.smtp-host=127.0.0.1",
        "puma.auth.ownership.timeout-seconds=2"
})
class MailboxOwnershipDeliveryFailureTest {
    private static final int CLOSED_PORT = freePort();

    @DynamicPropertySource
    static void smtpPort(DynamicPropertyRegistry registry) {
        registry.add("puma.auth.ownership.smtp-port", () -> CLOSED_PORT);
    }

    private static final HttpClient CLIENT = HttpClient.newBuilder()
            .connectTimeout(Duration.ofSeconds(5)).followRedirects(HttpClient.Redirect.NEVER).build();

    @LocalServerPort int port;
    @Autowired AuthChallengeRepository challenges;

    @Test
    void whenTheMailCannotBeSentTheChallengeFailsAndLeavesNoUsableCode() throws Exception {
        HttpResponse<String> response = post("/api/v1/auth/challenge",
                "{\"email\":\"zhang@stu.pku.edu.cn\"}");
        assertThat(response.statusCode()).as("投递失败必须是 503，不能假装成功：%s", response.body()).isEqualTo(503);
        assertThat(response.body()).contains("upstream_unavailable");

        assertThat(challenges.count())
                .as("没送出去的码不能留在库里（F19）")
                .isZero();
        assertThat(post("/api/v1/auth/token", "{\"email\":\"zhang@stu.pku.edu.cn\",\"code\":\"123456\"}")
                .statusCode())
                .as("即便猜中形状正确的码也换不到令牌")
                .isEqualTo(401);
    }

    private static int freePort() {
        try (ServerSocket socket = new ServerSocket(0)) {
            return socket.getLocalPort();
        } catch (IOException exception) {
            throw new UncheckedIOException(exception);
        }
    }

    private HttpResponse<String> post(String path, String body) throws Exception {
        return CLIENT.send(HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + port + path))
                .timeout(Duration.ofSeconds(20)).header("Content-Type", "application/json")
                .POST(HttpRequest.BodyPublishers.ofString(body)).build(), HttpResponse.BodyHandlers.ofString());
    }
}
