package org.puma.auth;

import static org.assertj.core.api.Assertions.assertThat;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.Instant;
import java.util.Base64;
import java.util.List;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import tools.jackson.databind.ObjectMapper;

/**
 * SPEC S15-S19 / F13-F15：令牌吊销。
 *
 * <p>用真容器（`RANDOM_PORT`）而不是 MockMvc，因为这条护甲的价值就在于"整条 HTTP 路径上，
 * 一枚已经吊销的令牌确实进不来"；每个断言都配**反向对照**（未吊销的令牌必须仍然可用），
 * 否则"吊销"可以退化成一个把所有人挡在外面的实现，而那种实现在测试里也是绿的（SPEC M12）。
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT, properties = {
        "spring.datasource.url=jdbc:h2:mem:puma-revocation;DB_CLOSE_DELAY=-1",
        "spring.jpa.hibernate.ddl-auto=create-drop",
        "puma.pipeline-timeout-seconds=1",
        "puma.auth.required=true", "puma.auth.secret=" + TokenRevocationTest.SECRET,
        "puma.auth.ownership.mode=off"
})
class TokenRevocationTest {
    static final String SECRET = "revocation-test-secret-long-enough-0001";
    private static final String ZHANG = "zhang@stu.pku.edu.cn";
    private static final String LI = "li@stu.pku.edu.cn";

    private static final HttpClient CLIENT = HttpClient.newBuilder()
            .connectTimeout(Duration.ofSeconds(5)).followRedirects(HttpClient.Redirect.NEVER).build();

    @LocalServerPort int port;
    @Autowired RevocationStore revocations;
    @Autowired TokenLedger ledger;
    @Autowired TokenService tokens;
    @Autowired ObjectMapper mapper;

    @Test
    void revokingThePresentedTokenKillsItAndNothingElse() throws Exception {
        String zhang = issue(ZHANG);
        String li = issue(LI);
        assertThat(me(zhang).statusCode()).isEqualTo(200);
        assertThat(me(li).statusCode()).isEqualTo(200);

        HttpResponse<String> revoked = post("/api/v1/auth/revoke", zhang, "{\"scope\":\"token\"}");
        assertThat(revoked.statusCode()).isEqualTo(200);
        assertThat(mapper.readTree(revoked.body()).path("revoked").asInt()).isEqualTo(1);

        assertThat(me(zhang).statusCode()).as("已吊销的令牌必须立刻失效").isEqualTo(401);
        assertThat(me(li).statusCode()).as("别人的令牌不受影响（反向对照）").isEqualTo(200);
        assertThat(me(issue(ZHANG)).statusCode()).as("重新签发的新令牌必须可用（不是把所有令牌都废掉）").isEqualTo(200);
    }

    @Test
    void mailboxScopeRevokesEveryTokenOfThatMailboxOnly() throws Exception {
        String first = issue(ZHANG);
        String second = issue(ZHANG);
        String li = issue(LI);
        assertThat(me(first).statusCode()).isEqualTo(200);
        assertThat(me(second).statusCode()).isEqualTo(200);

        HttpResponse<String> revoked = post("/api/v1/auth/revoke", second, "{\"scope\":\"mailbox\"}");
        assertThat(revoked.statusCode()).isEqualTo(200);
        assertThat(mapper.readTree(revoked.body()).path("revoked").asInt()).isGreaterThanOrEqualTo(1);

        assertThat(me(first).statusCode()).as("同一邮箱的另一枚令牌也必须失效").isEqualTo(401);
        assertThat(me(second).statusCode()).isEqualTo(401);
        assertThat(me(li).statusCode()).as("跨邮箱必须无关（反向对照）").isEqualTo(200);
    }

    @Test
    void identityInTheBodyIsIgnoredSoNobodyCanLogSomebodyElseOut() throws Exception {
        String zhang = issue(ZHANG);
        String li = issue(LI);

        HttpResponse<String> response = post("/api/v1/auth/revoke", zhang,
                "{\"scope\":\"mailbox\",\"email\":\"" + LI + "\",\"sub\":\"" + LI + "\"}");
        assertThat(response.statusCode()).isEqualTo(200);

        assertThat(me(zhang).statusCode()).as("自己的令牌按 scope=mailbox 被吊销").isEqualTo(401);
        assertThat(me(li).statusCode()).as("body 里点名的邮箱不能被吊销（F14）").isEqualTo(200);
    }

    @Test
    void revocationIsIdempotentAndTheTableStaysBounded() throws Exception {
        String token = issue(ZHANG);
        assertThat(me(token).statusCode()).isEqualTo(200);
        assertThat(post("/api/v1/auth/revoke", token, "{\"scope\":\"token\"}").statusCode()).isEqualTo(200);

        String fresh = issue(ZHANG);
        HttpResponse<String> again = post("/api/v1/auth/revoke", fresh, "{}");
        assertThat(again.statusCode()).as("空 body 默认 scope=token").isEqualTo(200);
        // 幂等性在存储层可见：同一 jti 再吊销一次返回 0 而不是抛错。HTTP 层第二次必然 401，
        // 因为那枚令牌已经死了，连吊销端点都进不去（这正是"立刻失效"的意思）。
        assertThat(revocations.revoke("already-gone", ZHANG, Instant.now().plusSeconds(60))).isEqualTo(1);
        assertThat(revocations.revoke("already-gone", ZHANG, Instant.now().plusSeconds(60)))
                .as("重复吊销返回 0，不抛异常").isEqualTo(0);
        assertThat(post("/api/v1/auth/revoke", fresh, "{}").statusCode())
                .as("已吊销的令牌连吊销端点都进不去（401）").isEqualTo(401);

        // 过期条目必须被清掉：否则吊销表就是一个换了名字的内存泄漏（F15）。
        Instant past = Instant.now().minusSeconds(3600);
        for (int index = 0; index < 300; index++) {
            revocations.revoke("expired-" + index, ZHANG, past);
        }
        assertThat(revocations.count())
                .as("写入时顺带清理过期条目：行数应保持在很小的上界，而不是 300")
                .isLessThanOrEqualTo(10);
    }

    @Test
    void mailboxRevocationKeepsTheLedgerSoATokenIssuedInTheWindowStaysRevocable() throws Exception {
        // 这是一个**结构性**断言，代表一个进程内无法确定性复现的交错（所以没有变异体去杀它，我
        // 也不假装有一条"假并发"测试）：revokeAll 先读签发台账、再写吊销表。若它顺手把该邮箱的
        // 台账行整批删掉，那么"恰好在这两步之间签发出来的令牌"就既没有被吊销、也再不可见 ——
        // 它会躲过之后**每一次** mailbox 吊销，直到自己过期。留下这些行是安全的：重复吊销只会
        // 返回 0，而它们仍会被按 expiresAt 清理（有界性由另一个用例断言）。
        String first = issue(ZHANG);
        String second = issue(ZHANG);
        List<String> jtis = List.of(tokens.verifyDetailed(first, Instant.now()).jti(),
                tokens.verifyDetailed(second, Instant.now()).jti());
        assertThat(liveJtis()).as("两枚令牌都必须记在账本里").containsAll(jtis);

        HttpResponse<String> revoked = post("/api/v1/auth/revoke", second, "{\"scope\":\"mailbox\"}");
        assertThat(revoked.statusCode()).isEqualTo(200);
        assertThat(mapper.readTree(revoked.body()).path("revoked").asInt()).isGreaterThanOrEqualTo(2);
        assertThat(me(first).statusCode()).isEqualTo(401);
        assertThat(me(second).statusCode()).isEqualTo(401);

        assertThat(liveJtis())
                .as("吊销后仍要能在账本里看到这些 jti，否则并发签发的那一枚会永久逃逸")
                .containsAll(jtis);
        // 幂等：再来一次不得重复计数，也不得把别人的行抹掉。
        HttpResponse<String> again = post("/api/v1/auth/revoke",
                issue(ZHANG), "{\"scope\":\"mailbox\"}");
        assertThat(again.statusCode()).isEqualTo(200);
        assertThat(mapper.readTree(again.body()).path("revoked").asInt())
                .as("已经吊销过的行不该再计一次")
                .isEqualTo(1);
    }

    @Test
    void rejectionsAndUnsupportedScopesAreBounded() throws Exception {
        String token = issue(ZHANG);
        assertThat(post("/api/v1/auth/revoke", token, "{\"scope\":\"everything\"}").statusCode()).isEqualTo(400);
        assertThat(post("/api/v1/auth/revoke", null, "{}").statusCode()).isEqualTo(401);
        assertThat(post("/api/v1/auth/revoke", "not-a-token", "{}").statusCode()).isEqualTo(401);
        assertThat(me(token).statusCode()).as("被拒的吊销请求不得误伤令牌").isEqualTo(200);
    }

    @Test
    void aTokenWithoutAnIdCannotBeRevokedAndIsThereforeRefused() throws Exception {
        String fingerprint = mapper.readTree(me(issue(ZHANG)).body()).path("policy").asString();
        String withoutJti = sign("{\"iss\":\"puma\",\"sub\":\"" + ZHANG + "\",\"iat\":"
                + (Instant.now().getEpochSecond() - 10) + ",\"exp\":"
                + (Instant.now().getEpochSecond() + 3600) + ",\"pol\":\"" + fingerprint + "\"}");
        assertThat(withoutJti).isNotBlank();
        assertThat(me(withoutJti).statusCode()).as("没有 jti 的令牌无法被吊销，所以必须直接拒绝（S19）").isEqualTo(401);
    }

    // ------------------------------------------------------------------ helpers

    /** 账本里当前可见的 jti（该类共用一个内存库，所以断言用"包含"而不是"等于"）。 */
    private List<String> liveJtis() {
        return ledger.liveFor(ZHANG, Instant.now()).stream().map(IssuedToken::getJti).toList();
    }

    private String issue(String email) throws Exception {
        HttpResponse<String> response = post("/api/v1/auth/token", null, "{\"email\":\"" + email + "\"}");
        assertThat(response.statusCode()).as("签发令牌必须成功：%s", response.body()).isEqualTo(200);
        String token = mapper.readTree(response.body()).path("token").asString();
        assertThat(token).isNotBlank();
        return token;
    }

    private HttpResponse<String> me(String token) throws Exception {
        HttpRequest.Builder builder = HttpRequest.newBuilder(URI.create(base() + "/api/v1/auth/me"))
                .timeout(Duration.ofSeconds(10)).GET();
        if (token != null) {
            builder.header("Authorization", "Bearer " + token);
        }
        return CLIENT.send(builder.build(), HttpResponse.BodyHandlers.ofString());
    }

    private HttpResponse<String> post(String path, String token, String body) throws Exception {
        HttpRequest.Builder builder = HttpRequest.newBuilder(URI.create(base() + path))
                .timeout(Duration.ofSeconds(10))
                .header("Content-Type", "application/json")
                .POST(HttpRequest.BodyPublishers.ofString(body));
        if (token != null) {
            builder.header("Authorization", "Bearer " + token);
        }
        return CLIENT.send(builder.build(), HttpResponse.BodyHandlers.ofString());
    }

    private String base() {
        return "http://127.0.0.1:" + port;
    }

    private static String sign(String claimsJson) {
        Base64.Encoder encoder = Base64.getUrlEncoder().withoutPadding();
        String header = encoder.encodeToString("{\"alg\":\"HS256\",\"typ\":\"JWT\"}".getBytes(StandardCharsets.UTF_8));
        String payload = encoder.encodeToString(claimsJson.getBytes(StandardCharsets.UTF_8));
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(SECRET.getBytes(StandardCharsets.UTF_8), "HmacSHA256"));
            return header + "." + payload + "."
                    + encoder.encodeToString(mac.doFinal((header + "." + payload).getBytes(StandardCharsets.UTF_8)));
        } catch (java.security.GeneralSecurityException exception) {
            throw new IllegalStateException(exception);
        }
    }
}
