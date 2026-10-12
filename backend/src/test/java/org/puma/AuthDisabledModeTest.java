package org.puma;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.time.Instant;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.puma.auth.Caller;
import org.puma.auth.TokenService;
import org.puma.questions.QuestionRecord;
import org.puma.questions.QuestionRepository;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.test.web.servlet.MockMvc;

/**
 * SPEC S5 / F12: {@code PUMA_AUTH_REQUIRED=false} is the documented local-only switch. Turning
 * authentication off must open the business routes to anonymous callers without weakening the other
 * half of the filter: a token that IS presented is still verified, and history keeps its per-mailbox
 * scoping (the anonymous caller gets a mailbox of its own rather than everybody's records).
 */
@SpringBootTest(properties = {
        "spring.datasource.url=jdbc:h2:mem:puma-auth-off;DB_CLOSE_DELAY=-1",
        "spring.jpa.hibernate.ddl-auto=create-drop",
        "puma.auth.required=false", "puma.auth.secret=test-only-secret-that-is-long-enough-1234"
})
@AutoConfigureMockMvc
class AuthDisabledModeTest {
    private static final String STUDENT = "student@stu.puma.edu.cn";

    @Autowired MockMvc mvc;
    @Autowired QuestionRepository repository;
    @Autowired TokenService tokens;

    @BeforeEach
    void reset() {
        repository.deleteAll();
    }

    @Test
    void revocationStillRequiresAnIdentityWhenAuthenticationIsOptional() throws Exception {
        // 关掉鉴权只是"业务路由允许匿名"，不等于"任何人都能调吊销端点"：匿名调用者没有可吊销的
        // 身份，控制器必须拒绝。没有这条断言，那个控制器守卫就只是一句没人验过的注释。
        mvc.perform(org.springframework.test.web.servlet.request.MockMvcRequestBuilders
                        .post("/api/v1/auth/revoke")
                        .contentType(org.springframework.http.MediaType.APPLICATION_JSON)
                        .content("{\"scope\":\"mailbox\"}"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("unauthorized"));
    }

    @Test
    void anonymousCallersGetAnEmptyHistoryOfTheirOwn() throws Exception {
        mvc.perform(get("/api/v1/questions"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(0))
                .andExpect(jsonPath("$.items.length()").value(0))
                .andExpect(jsonPath("$.limit").value(20))
                .andExpect(jsonPath("$.offset").value(0));
    }

    @Test
    void aPresentTokenIsStillVerifiedWhenAuthenticationIsOptional() throws Exception {
        String token = tokens.issue(STUDENT, Instant.now()).token();
        for (String header : List.of("Bearer not-a-token", "Bearer " + token + "x", "Basic abc",
                "Bearer", "Bearer    ")) {
            mvc.perform(get("/api/v1/questions").header("Authorization", header))
                    .andExpect(status().isUnauthorized())
                    .andExpect(jsonPath("$.code").value("unauthorized"))
                    .andExpect(jsonPath("$.status").value(401));
        }
        mvc.perform(get("/api/v1/questions").header("Authorization", "Bearer " + token))
                .andExpect(status().isOk());
    }

    @Test
    void historyStaysScopedToTheMailboxThatOwnsIt() throws Exception {
        repository.save(new QuestionRecord("anon", Instant.parse("2026-01-01T00:00:00Z"),
                Caller.ANONYMOUS, "{\"id\":\"anon\"}"));
        repository.save(new QuestionRecord("mine", Instant.parse("2026-01-01T00:00:01Z"),
                STUDENT, "{\"id\":\"mine\"}"));
        String token = tokens.issue(STUDENT, Instant.now()).token();

        mvc.perform(get("/api/v1/questions"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(1))
                .andExpect(jsonPath("$.items[0].id").value("anon"));
        mvc.perform(get("/api/v1/questions").header("Authorization", "Bearer " + token))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(1))
                .andExpect(jsonPath("$.items[0].id").value("mine"));
        mvc.perform(get("/api/v1/questions/anon").header("Authorization", "Bearer " + token))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("not_found"));
        assertThat(repository.count()).isEqualTo(2);
    }
}
