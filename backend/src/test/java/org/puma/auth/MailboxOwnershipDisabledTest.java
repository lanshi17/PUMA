package org.puma.auth;

import static org.assertj.core.api.Assertions.assertThat;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import tools.jackson.databind.ObjectMapper;

/**
 * SPEC S26 / F22 / M10：`mode=off` 时必须与旧行为**逐项一致**。
 *
 * <p>这条测试的价值在于"新增的归属验证不能顺手把默认部署改坏"：默认配置下面向旧客户端的单步流程
 * 必须原样可用，而 code 专用端点必须明确拒绝（400），不能悄悄变成"总是成功"的空壳。
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT, properties = {
        "spring.datasource.url=jdbc:h2:mem:puma-ownership-off;DB_CLOSE_DELAY=-1",
        "spring.jpa.hibernate.ddl-auto=create-drop",
        "puma.pipeline-timeout-seconds=1",
        "puma.auth.required=true", "puma.auth.secret=ownership-off-secret-long-enough-0001"
})
class MailboxOwnershipDisabledTest {
    private static final HttpClient CLIENT = HttpClient.newBuilder()
            .connectTimeout(Duration.ofSeconds(5)).followRedirects(HttpClient.Redirect.NEVER).build();

    @LocalServerPort int port;
    @Autowired OwnershipProperties properties;
    @Autowired ObjectMapper mapper;

    @Test
    void ownershipDefaultsToOffAndTheOldSingleStepFlowStillWorks() throws Exception {
        assertThat(properties.getMode()).as("默认必须是 off：默认配置等价于上一版行为").isEqualTo("off");
        assertThat(properties.codeRequired()).isFalse();

        HttpResponse<String> token = post("/api/v1/auth/token", "{\"email\":\"zhang@stu.pku.edu.cn\"}");
        assertThat(token.statusCode()).isEqualTo(200);
        String issued = mapper.readTree(token.body()).path("token").asString();
        assertThat(issued).isNotBlank();
        assertThat(me(issued).statusCode()).isEqualTo(200);

        HttpResponse<String> challenge = post("/api/v1/auth/challenge", "{\"email\":\"zhang@stu.pku.edu.cn\"}");
        assertThat(challenge.statusCode()).as("关掉归属验证时 challenge 必须明确拒绝，而不是假装成功").isEqualTo(400);
        assertThat(challenge.body()).contains("invalid_request");
    }

    private HttpResponse<String> me(String token) throws Exception {
        return CLIENT.send(HttpRequest.newBuilder(URI.create(base() + "/api/v1/auth/me"))
                .timeout(Duration.ofSeconds(10)).header("Authorization", "Bearer " + token).GET().build(),
                HttpResponse.BodyHandlers.ofString());
    }

    private HttpResponse<String> post(String path, String body) throws Exception {
        return CLIENT.send(HttpRequest.newBuilder(URI.create(base() + path))
                .timeout(Duration.ofSeconds(10)).header("Content-Type", "application/json")
                .POST(HttpRequest.BodyPublishers.ofString(body)).build(), HttpResponse.BodyHandlers.ofString());
    }

    private String base() {
        return "http://127.0.0.1:" + port;
    }
}
