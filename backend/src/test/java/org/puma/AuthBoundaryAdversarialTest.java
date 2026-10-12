package org.puma;

import static org.assertj.core.api.Assertions.assertThat;
import static org.hamcrest.Matchers.containsString;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.multipart;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.request;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Base64;
import java.util.List;
import java.util.Set;
import java.util.TreeSet;
import org.junit.jupiter.api.Test;
import org.puma.api.ApiErrorCode;
import org.puma.auth.AuthFilter;
import org.puma.auth.TokenService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.HttpMethod;
import org.springframework.http.MediaType;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.RequestBuilder;
import org.springframework.test.web.servlet.MvcResult;
import org.springframework.test.web.servlet.request.MockHttpServletRequestBuilder;
import org.springframework.test.web.servlet.request.MockMultipartHttpServletRequestBuilder;
import org.springframework.web.bind.annotation.RequestMethod;
import org.springframework.web.servlet.mvc.method.RequestMappingInfo;
import org.springframework.web.servlet.mvc.method.annotation.RequestMappingHandlerMapping;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

/**
 * SPEC S1 / S8, failure model F1 and F7: the authorization boundary is verified from the served
 * route table rather than from a hand-kept list of paths, so a future route that forgets to be
 * private fails this test instead of shipping an open endpoint. The error envelope is then attacked
 * for unbounded detail and for leaking the caller's own token into a response body.
 */
@SpringBootTest(properties = {
        "spring.datasource.url=jdbc:h2:mem:puma-adversarial;DB_CLOSE_DELAY=-1",
        "spring.jpa.hibernate.ddl-auto=create-drop",
        "puma.auth.required=true", "puma.auth.secret=test-only-secret-that-is-long-enough-1234"
})
@AutoConfigureMockMvc
class AuthBoundaryAdversarialTest {
    private static final String STUDENT = "student@stu.puma.edu.cn";
    private static final byte[] PNG = Base64.getDecoder().decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aX1kAAAAASUVORK5CYII=");
    private static final int MAX_DETAIL_LENGTH = 500;

    private String callerToken;

    @Autowired MockMvc mvc;
    @Autowired ObjectMapper mapper;
    @Autowired TokenService tokens;

    @Autowired
    @Qualifier("requestMappingHandlerMapping")
    RequestMappingHandlerMapping mappings;

    @Test
    void everyServedPrivateRouteRejectsAnonymousCallers() throws Exception {
        Set<String> privateRoutes = new TreeSet<>();
        Set<String> publicRoutes = new TreeSet<>();
        for (var entry : mappings.getHandlerMethods().entrySet()) {
            RequestMappingInfo info = entry.getKey();
            for (String pattern : info.getPatternValues()) {
                if (!pattern.startsWith("/api/v1")) {
                    continue;
                }
                String concrete = pattern.replaceAll("\\{[^}]+}", "probe");
                for (RequestMethod method : info.getMethodsCondition().getMethods()) {
                    String route = method.name() + " " + concrete;
                    if (AuthFilter.anonymousPaths().contains(pattern)) {
                        publicRoutes.add(route);
                    } else {
                        privateRoutes.add(route);
                    }
                }
            }
        }
        // 空扫描是"绿得没有意义"的典型形态，因此先钉住规模。
        System.out.println("[auth-sweep] 私有路由 " + privateRoutes.size() + " 条: " + privateRoutes);
        System.out.println("[auth-sweep] 公开路由 " + publicRoutes.size() + " 条: " + publicRoutes);
        assertThat(privateRoutes).as("映射表里必须真的存在私有路由").isNotEmpty();
        // SPEC C/D 之后公开路由是 4 条（新增 challenge）；这里逐条列出而不是只数个数，
        // 这样任何一次"悄悄多开一个匿名入口"都会红，而不是被一个数字恰好容纳。
        assertThat(publicRoutes).containsExactlyInAnyOrder(
                "GET /api/v1/health", "POST /api/v1/auth/token", "GET /api/v1/auth/policy",
                "POST /api/v1/auth/challenge");

        List<String> leaked = new ArrayList<>();
        for (String route : privateRoutes) {
            String[] split = route.split(" ", 2);
            int code = mvc.perform(request(HttpMethod.valueOf(split[0]), split[1]))
                    .andExpect(header().string("WWW-Authenticate", containsString("Bearer")))
                    .andExpect(jsonPath("$.code").value("unauthorized"))
                    .andExpect(jsonPath("$.status").value(401))
                    .andReturn().getResponse().getStatus();
            if (code != 401) {
                leaked.add(route + " -> " + code);
            }
        }
        assertThat(leaked).as("这些路由在无令牌时没有返回 401").isEmpty();

        for (String route : publicRoutes) {
            String[] split = route.split(" ", 2);
            int code = mvc.perform(request(HttpMethod.valueOf(split[0]), split[1]))
                    .andReturn().getResponse().getStatus();
            assertThat(code).as("公开路由 %s 不得要求令牌", route).isNotEqualTo(401);
        }
    }

    @Test
    void errorEnvelopesAreBoundedAndNeverCarryTokenMaterial() throws Exception {
        callerToken = tokens.issue(STUDENT, Instant.now()).token();
        String token = callerToken;
        List<Case> cases = List.of(
                new Case("匿名访问业务路由", get("/api/v1/questions")),
                new Case("非学生邮箱", request(HttpMethod.POST, "/api/v1/auth/token")
                        .contentType(MediaType.APPLICATION_JSON).content("{\"email\":\"a@example.com\"}")),
                new Case("畸形邮箱", request(HttpMethod.POST, "/api/v1/auth/token")
                        .contentType(MediaType.APPLICATION_JSON).content("{\"email\":\"not-an-address\"}")),
                new Case("被改动的令牌", get("/api/v1/questions").header("Authorization", "Bearer " + token + "x")),
                new Case("他人的记录", authed(get("/api/v1/questions/probe"))),
                new Case("方法不允许", authed(delete("/api/v1/questions"))),
                new Case("未知路由", authed(get("/api/v1/nope"))),
                new Case("超长 JSON", authed(post("/api/v1/experiments")
                        .contentType(MediaType.APPLICATION_JSON).content(" ".repeat(65_537)))),
                new Case("测试分区缺选择", authed(post("/api/v1/experiments")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"split\":\"test\",\"strategies\":[\"direct_vqa\"],\"limit\":1}"))),
                new Case("不支持的图片类型", authed(multipart("/api/v1/questions")
                        .file(new MockMultipartFile("image", "x.svg", "image/svg+xml", PNG)).param("question", "Q"))));

        for (Case item : cases) {
            MvcResult result = mvc.perform(item.request()).andReturn();
            int status = result.getResponse().getStatus();
            String body = result.getResponse().getContentAsString(StandardCharsets.UTF_8);
            assertThat(status).as("%s 必须是客户端错误", item.name()).isBetween(400, 499);
            assertThat(body).as("%s 必须有 JSON 错误信封", item.name()).isNotBlank();

            JsonNode envelope = mapper.readTree(body);
            Set<String> fields = new TreeSet<>();
            envelope.properties().forEach(field -> fields.add(field.getKey()));
            assertThat(fields).as("%s 的信封字段", item.name()).containsExactlyInAnyOrder("detail", "code", "status");
            assertThat(envelope.path("status").asInt()).as("%s 的 status 字段", item.name()).isEqualTo(status);
            assertThat(envelope.path("code").asString())
                    .as("%s 的 code 字段", item.name())
                    .isEqualTo(ApiErrorCode.forStatus(status));
            String detail = envelope.path("detail").asString();
            assertThat(detail).as("%s 的 detail 必须是有界文本", item.name())
                    .isNotEmpty().hasSizeLessThanOrEqualTo(MAX_DETAIL_LENGTH);
            assertThat(detail).as("%s 的 detail 不得回显调用者的令牌", item.name())
                    .doesNotContain(token)
                    .doesNotContain(token.substring(5, 25));
            assertThat(body).as("%s 的响应体不得包含令牌", item.name())
                    .doesNotContain(token)
                    .doesNotContain(token.substring(5, 25));
        }
    }

    /** Same caller for every authenticated probe, so "does the response echo my token" is meaningful. */
    private MockHttpServletRequestBuilder authed(MockHttpServletRequestBuilder request) {
        return request.header("Authorization", "Bearer " + callerToken);
    }

    private MockMultipartHttpServletRequestBuilder authed(MockMultipartHttpServletRequestBuilder request) {
        return request.header("Authorization", "Bearer " + callerToken);
    }

    private record Case(String name, RequestBuilder request) {}
}
