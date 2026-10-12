package org.puma.auth;

import static org.assertj.core.api.Assertions.assertThat;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.web.bind.annotation.RequestMethod;
import org.springframework.web.servlet.mvc.method.RequestMappingInfo;
import org.springframework.web.servlet.mvc.method.annotation.RequestMappingHandlerMapping;

/**
 * SPEC S1 / F1，独立验证者 D1 的回归护甲：**百分号编码的路径不得绕过鉴权**。
 *
 * <p>为什么必须用真容器（`webEnvironment = RANDOM_PORT` + JDK HttpClient）而不是 MockMvc：
 * 这个缺陷的本质是"过滤器看到的是**未解码**的 `getRequestURI()`，而 Spring 按**已解码**路径路由"，
 * 而解码是 Servlet 容器（Tomcat）做的。MockMvc 里没有容器，复现不出真实的解码差异 —— 用 MockMvc
 * 写这条断言会得到一个永远绿的摆设测试。
 *
 * <p>实测缺陷（修复前）：`curl -i 'http://127.0.0.1:PORT/%61pi/v1/questions'` 无令牌 → 200/502，
 * 而 `/api/v1/questions` → 401。13/13 私有路由全部可无令牌到达，写路由也会落库。
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT, properties = {
        "spring.datasource.url=jdbc:h2:mem:puma-encoded-path;DB_CLOSE_DELAY=-1",
        "spring.jpa.hibernate.ddl-auto=create-drop",
        "puma.pipeline-timeout-seconds=1",
        "puma.auth.required=true", "puma.auth.secret=test-only-secret-that-is-long-enough-1234"
})
class EncodedPathAuthBypassTest {
    /** `/api/` 前缀的三种等价编码写法：整段编码、只编码第一个字母、只编码第二个字母。 */
    private static final List<String> PREFIX_ENCODINGS = List.of("/%61pi/", "/a%70i/", "/%61%70%69/");

    private static final HttpClient CLIENT = HttpClient.newBuilder()
            .connectTimeout(Duration.ofSeconds(5)).followRedirects(HttpClient.Redirect.NEVER).build();

    @LocalServerPort int port;

    @Autowired
    @Qualifier("requestMappingHandlerMapping")
    RequestMappingHandlerMapping mappings;

    @Test
    void everyPrivateRouteRejectsAnonymousCallersEvenWhenThePathIsPercentEncoded() throws Exception {
        Set<String> privateRoutes = privateRoutes();
        // 空扫描是"绿得没有意义"的典型形态，先钉住规模（与手写清单无关，来自映射表）。
        System.out.println("[encoded-path-sweep] 私有路由 " + privateRoutes.size() + " 条");
        assertThat(privateRoutes).isNotEmpty();

        List<String> bypasses = new ArrayList<>();
        for (String route : privateRoutes) {
            String[] split = route.split(" ", 2);
            String method = split[0];
            String path = split[1];

            assertThat(send(method, path)).as("字面路径 %s 必须 401，否则扫描本身失效", route).isEqualTo(401);

            for (String encoding : PREFIX_ENCODINGS) {
                String encoded = path.replace("/api/", encoding);
                int status = send(method, encoded);
                if (status != 401) {
                    bypasses.add(method + " " + encoded + " -> " + status);
                }
            }
        }
        assertThat(bypasses).as("这些百分号编码路径绕过了鉴权").isEmpty();
    }

    /** 容器会做的规范化（`;` 参数、重复斜杠、`.`/`..`）与各种编码变形。 */
    private static final List<String> PATH_VARIANTS = List.of(
            "/%61pi/v1/questions",
            "/a%70i/v1/questions",
            "/%61%70%69/v1/questions",
            "/%2561pi/v1/questions",
            "//api//v1//questions",
            "/api/v1/./questions",
            "/api/v1/foo/../questions",
            "/api/./v1/questions",
            "/./api/v1/questions",
            "/foo/../api/v1/questions",
            "/api/v1/questions/",
            "/api/v1/questions;x=1",
            "/api;x/v1/questions",
            "/api%3Bx/v1/questions",
            "/api/v1;x/questions");

    @Test
    void normalisationAndEncodingVariantsCannotReachAPrivateHandler() throws Exception {
        // D1 的同类风险：容器做的规范化比"解码"更多（`;` 参数、重复斜杠、`.`/`..`）。修复后，
        // 任何**规范化到 /api/ 下**的形态都必须在过滤器处就 401 —— 过滤器在路由之前，所以
        // 401 与"该路由是否存在"无关。
        Map<String, Integer> expected = new LinkedHashMap<>();
        PATH_VARIANTS.forEach(variant -> expected.put(variant, 401));
        // 唯一例外：双重编码。Tomcat/Spring 只解码一次，`%25` 解出的是字面量 `%`，单次解码后为
        // `/%61pi/v1/questions`，**没有任何 handler 匹配它**，所以是 404 而不是 401。
        // 把 404 钉死是有意的：将来若有人引入二次解码，这里会变成 200，测试立刻失败 —— 那正是警报。
        expected.put("/%2561pi/v1/questions", 404);

        Map<String, Integer> actual = new LinkedHashMap<>();
        expected.keySet().forEach(variant -> actual.put(variant, sendQuietly("GET", variant)));

        assertThat(actual).as("路径变体的状态码必须与预期一致（401 = 过滤器拦下；404 = 单次解码后无此路由）")
                .isEqualTo(expected);
        assertThat(actual.values()).as("任何变体都不得得到 2xx —— 那意味着无令牌到达了私有 handler")
                .allMatch(status -> status < 200 || status > 299);
    }

    @Test
    void theEncodedSpellingOfAPublicRouteStaysReachable() throws Exception {
        // 反向对照：修复不能是"凡带 %% 一律 401" —— 解码后是公开路由的形态必须仍然可达。
        assertThat(send("GET", "/api/v1/health")).isEqualTo(200);
        assertThat(send("GET", "/%61pi/v1/health")).isEqualTo(200);
    }

    private int sendQuietly(String method, String path) {
        try {
            return send(method, path);
        } catch (Exception exception) {
            throw new IllegalStateException(exception);
        }
    }

    private int send(String method, String path) throws Exception {
        HttpRequest request = HttpRequest.newBuilder()
                .uri(URI.create("http://127.0.0.1:" + port + path))
                .timeout(Duration.ofSeconds(10))
                .method(method, HttpRequest.BodyPublishers.noBody())
                .build();
        return CLIENT.send(request, HttpResponse.BodyHandlers.discarding()).statusCode();
    }

    /** 路由清单来自真实映射表，不手写；`{id}` 换成固定探针值。 */
    private Set<String> privateRoutes() {
        Set<String> routes = new TreeSet<>();
        for (var entry : mappings.getHandlerMethods().entrySet()) {
            RequestMappingInfo info = entry.getKey();
            for (String pattern : info.getPatternValues()) {
                if (!pattern.startsWith("/api/v1") || AuthFilter.anonymousPaths().contains(pattern)) {
                    continue;
                }
                String concrete = pattern.replaceAll("\\{[^}]+}", "probe");
                for (RequestMethod method : info.getMethodsCondition().getMethods()) {
                    routes.add(method.name() + " " + concrete);
                }
            }
        }
        return routes;
    }
}
