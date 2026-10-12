package org.puma.sdk;

import static org.assertj.core.api.Assertions.assertThat;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.puma.sdk.model.QuestionPage;

/**
 * SPEC S12 / F11: a shared client is handed to several threads. The token cache is the one piece of
 * mutable state on that path, so it must be fetched exactly once under contention — a
 * double-fetch would burn the backend's token endpoint, and a torn read would hand a half-built
 * token to a request.
 */
class TokenManagerConcurrencyTest {
    private static final String STUDENT = "zhang@stu.pku.edu.cn";
    private static final int THREADS = 16;
    private static final AtomicInteger TOKEN_CALLS = new AtomicInteger();
    private static final AtomicInteger HISTORY_CALLS = new AtomicInteger();
    private static HttpServer server;

    @BeforeAll
    static void start() throws IOException {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.setExecutor(Executors.newVirtualThreadPerTaskExecutor());
        server.createContext("/", TokenManagerConcurrencyTest::handle);
        server.start();
    }

    @AfterAll
    static void stop() {
        server.stop(0);
    }

    @BeforeEach
    void reset() {
        TOKEN_CALLS.set(0);
        HISTORY_CALLS.set(0);
    }

    @Test
    void sixteenThreadsOnASharedClientFetchExactlyOneToken() throws Exception {
        List<Throwable> failures = Collections.synchronizedList(new ArrayList<>());
        List<QuestionPage> pages = Collections.synchronizedList(new ArrayList<>());
        try (PumaClient client = PumaClient.builder().baseUrl(baseUrl()).email(STUDENT).maxAttempts(2).build()) {
            ExecutorService pool = Executors.newFixedThreadPool(THREADS);
            CountDownLatch ready = new CountDownLatch(THREADS);
            CountDownLatch go = new CountDownLatch(1);
            for (int index = 0; index < THREADS; index++) {
                pool.submit(() -> {
                    ready.countDown();
                    try {
                        go.await();
                        pages.add(client.history());
                    } catch (Throwable failure) {
                        failures.add(failure);
                    }
                });
            }
            assertThat(ready.await(10, TimeUnit.SECONDS)).as("线程未全部就绪").isTrue();
            go.countDown();
            pool.shutdown();
            assertThat(pool.awaitTermination(30, TimeUnit.SECONDS)).as("线程池未在 30 秒内结束").isTrue();
        }
        assertThat(failures).as("并发调用不得失败").isEmpty();
        assertThat(pages).hasSize(THREADS);
        assertThat(pages).allSatisfy(page -> assertThat(page.total()).isZero());
        assertThat(TOKEN_CALLS.get()).as("并发首用时令牌只能拉取一次").isEqualTo(1);
        assertThat(HISTORY_CALLS.get()).as("每个线程各问一次历史").isEqualTo(THREADS);
    }

    private static void handle(HttpExchange exchange) throws IOException {
        try (exchange) {
            String path = exchange.getRequestURI().getPath();
            byte[] body;
            if (path.equals("/api/v1/auth/token")) {
                TOKEN_CALLS.incrementAndGet();
                sleep(50);
                body = utf8("{\"email\":\"" + STUDENT + "\",\"token\":\"token-1\",\"token_type\":\"Bearer\","
                        + "\"expires_at\":\"2999-01-01T00:00:00Z\",\"policy\":\"p\"}");
                respond(exchange, 200, body);
                return;
            }
            HISTORY_CALLS.incrementAndGet();
            String authorization = exchange.getRequestHeaders().getFirst("Authorization");
            if (!"Bearer token-1".equals(authorization)) {
                respond(exchange, 401, utf8("{\"detail\":\"A valid bearer token is required\","
                        + "\"code\":\"unauthorized\",\"status\":401}"));
                return;
            }
            respond(exchange, 200, utf8("{\"items\":[],\"total\":0,\"limit\":20,\"offset\":0}"));
        }
    }

    private static void respond(HttpExchange exchange, int status, byte[] body) throws IOException {
        exchange.getResponseHeaders().set("Content-Type", "application/json");
        exchange.sendResponseHeaders(status, body.length);
        exchange.getResponseBody().write(body);
    }

    private static byte[] utf8(String value) {
        return value.getBytes(StandardCharsets.UTF_8);
    }

    private static void sleep(long millis) {
        try {
            Thread.sleep(millis);
        } catch (InterruptedException exception) {
            Thread.currentThread().interrupt();
        }
    }

    private static String baseUrl() {
        return "http://127.0.0.1:" + server.getAddress().getPort();
    }
}
