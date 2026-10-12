import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;

import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.BiFunction;

import org.puma.sdk.PumaApiException;
import org.puma.sdk.PumaClient;
import org.puma.sdk.PumaTransportException;
import org.puma.sdk.Strategy;

/** Independent verifier probe for the PUMA Java SDK (criterion 6). */
public final class SdkProbe {

    record Resp(int status, String body) {}

    static final class Rec {
        final String method;
        final String path;
        final String contentType;
        final String body;
        Rec(String method, String path, String contentType, String body) {
            this.method = method; this.path = path; this.contentType = contentType; this.body = body;
        }
    }

    static final class Stub implements AutoCloseable {
        final HttpServer server;
        final List<Rec> recs = Collections.synchronizedList(new ArrayList<>());
        volatile BiFunction<String, String, Resp> handler;

        Stub() throws IOException {
            server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
            server.createContext("/", (HttpExchange ex) -> {
                byte[] raw = ex.getRequestBody().readAllBytes();
                String ct = ex.getRequestHeaders().getFirst("Content-Type");
                recs.add(new Rec(ex.getRequestMethod(), ex.getRequestURI().getPath(), ct,
                        new String(raw, StandardCharsets.ISO_8859_1)));
                Resp r = handler.apply(ex.getRequestMethod(), ex.getRequestURI().getPath());
                byte[] out = (r.body() == null ? "" : r.body()).getBytes(StandardCharsets.UTF_8);
                ex.getResponseHeaders().add("Content-Type", "application/json");
                ex.sendResponseHeaders(r.status(), out.length == 0 ? -1 : out.length);
                if (out.length > 0) {
                    ex.getResponseBody().write(out);
                }
                ex.close();
            });
            server.start();
        }

        String base() {
            return "http://127.0.0.1:" + server.getAddress().getPort();
        }

        int count(String method, String path) {
            synchronized (recs) {
                int n = 0;
                for (Rec r : recs) {
                    if (r.method.equals(method) && r.path.equals(path)) {
                        n++;
                    }
                }
                return n;
            }
        }

        Rec last(String method, String path) {
            synchronized (recs) {
                Rec found = null;
                for (Rec r : recs) {
                    if (r.method.equals(method) && r.path.equals(path)) {
                        found = r;
                    }
                }
                return found;
            }
        }

        int total() {
            return recs.size();
        }

        @Override
        public void close() {
            server.stop(0);
        }
    }

    static final byte[] PNG = new byte[] {(byte) 0x89, 'P', 'N', 'G', 13, 10, 26, 10, 0, 0, 0, 0};

    static int failures = 0;

    static void check(String name, boolean ok, String detail) {
        if (!ok) {
            failures++;
        }
        System.out.printf("  %s %s %s%n", ok ? "ok  " : "FAIL", name, detail);
    }

    public static void main(String[] args) throws Exception {
        criterionA();
        criterionA429();
        criterionB();
        criterionC();
        criterionD();
        System.out.println();
        System.out.println("SDK PROBE FAILURES: " + failures);
        System.out.flush();
    }

    // ------------------------------------------------------------------ (a) no retry on 5xx
    static void criterionA() throws Exception {
        System.out.println("== 6(a) POST /api/v1/questions must never be retried on 5xx ==");
        for (int status : new int[] {500, 502, 503, 504}) {
            try (Stub stub = new Stub()) {
                stub.handler = (m, p) -> new Resp(status, "{\"detail\":\"boom\",\"code\":\"upstream_unavailable\",\"status\":" + status + "}");
                try (PumaClient client = PumaClient.builder().baseUrl(stub.base()).token("fixed-token")
                        .maxAttempts(3).requestTimeout(Duration.ofSeconds(5)).build()) {
                    Throwable caught = null;
                    try {
                        client.ask(PNG, "a.png", "what is this?", Strategy.STAGED_AGENT);
                    } catch (Throwable t) {
                        caught = t;
                    }
                    int posts = stub.count("POST", "/api/v1/questions");
                    check("POST " + status + " -> exactly 1 request (got " + posts + ")", posts == 1, "");
                    check("POST " + status + " -> PumaApiException (got " + cls(caught) + ")",
                            caught instanceof PumaApiException, "");
                    if (caught instanceof PumaApiException api) {
                        check("POST " + status + " -> status " + api.status(), api.status() == status, "");
                    }
                    System.out.println("     thrown: " + describe(caught));
                }
            }
        }
        // control: GET is retried
        try (Stub stub = new Stub()) {
            stub.handler = (m, p) -> new Resp(503, "{\"detail\":\"boom\",\"code\":\"upstream_unavailable\",\"status\":503}");
            try (PumaClient client = PumaClient.builder().baseUrl(stub.base()).token("fixed-token")
                    .maxAttempts(3).requestTimeout(Duration.ofSeconds(5)).build()) {
                Throwable caught = null;
                try {
                    client.history();
                } catch (Throwable t) {
                    caught = t;
                }
                int gets = stub.count("GET", "/api/v1/questions");
                System.out.println("     control: GET 503 with maxAttempts=3 -> " + gets + " requests, thrown "
                        + describe(caught));
                check("GET 503 is retried (control, got " + gets + ")", gets == 3, "");
            }
        }
    }

    static void criterionA429() throws Exception {
        System.out.println("== D6: 429 handling (POST must not replay, GET may) ==");
        try (Stub stub = new Stub()) {
            stub.handler = (m, p) -> new Resp(429, "{\"detail\":\"slow down\",\"code\":\"invalid_request\",\"status\":429}");
            try (PumaClient client = PumaClient.builder().baseUrl(stub.base()).token("fixed-token")
                    .maxAttempts(3).requestTimeout(Duration.ofSeconds(5)).build()) {
                long t0 = System.nanoTime();
                Throwable caught = null;
                try {
                    client.ask(PNG, "a.png", "q", Strategy.STAGED_AGENT);
                } catch (Throwable t) {
                    caught = t;
                }
                long ms = (System.nanoTime() - t0) / 1_000_000;
                int posts = stub.count("POST", "/api/v1/questions");
                System.out.println("     POST 429 maxAttempts=3 -> " + posts + " requests, " + ms + "ms, thrown "
                        + describe(caught));
                check("POST 429 sends exactly 1 request (got " + posts + ")", posts == 1, "");
                check("POST 429 -> PumaApiException(429) (got " + describe(caught) + ")",
                        caught instanceof PumaApiException api && api.status() == 429, "");
                check("POST 429 -> code preserved from the body (got "
                                + (caught instanceof PumaApiException api ? api.code() : "-") + ")",
                        caught instanceof PumaApiException api && "invalid_request".equals(api.code()), "");
                check("POST 429 -> bounded time < 10s (got " + ms + "ms)", ms < 10_000, "");
            }
        }
        try (Stub stub = new Stub()) {
            stub.handler = (m, p) -> new Resp(429, "{\"detail\":\"slow down\",\"code\":\"invalid_request\",\"status\":429}");
            try (PumaClient client = PumaClient.builder().baseUrl(stub.base()).token("fixed-token")
                    .maxAttempts(3).requestTimeout(Duration.ofSeconds(5)).build()) {
                long t0 = System.nanoTime();
                Throwable caught = null;
                try {
                    client.history();
                } catch (Throwable t) {
                    caught = t;
                }
                long ms = (System.nanoTime() - t0) / 1_000_000;
                int gets = stub.count("GET", "/api/v1/questions");
                System.out.println("     GET 429 maxAttempts=3 -> " + gets + " requests, " + ms + "ms, thrown "
                        + describe(caught));
                check("GET 429 still retried 3 times (got " + gets + ")", gets == 3, "");
                check("GET 429 -> PumaApiException(429) (got " + describe(caught) + ")",
                        caught instanceof PumaApiException api && api.status() == 429, "");
                check("GET 429 -> bounded time < 15s (got " + ms + "ms)", ms < 15_000, "");
            }
        }
        try (Stub stub = new Stub()) {
            stub.handler = (m, p) -> new Resp(429, "{}");
            try (PumaClient client = PumaClient.builder().baseUrl(stub.base()).token("t")
                    .maxAttempts(1).requestTimeout(Duration.ofSeconds(5)).build()) {
                try {
                    client.history();
                } catch (Throwable ignored) {
                }
                int gets = stub.count("GET", "/api/v1/questions");
                check("GET 429 with maxAttempts=1 -> 1 request (got " + gets + ")", gets == 1, "");
            }
        }
        for (int status : new int[] {500, 503}) {
            try (Stub stub = new Stub()) {
                stub.handler = (m, p) -> new Resp(status, "{}");
                try (PumaClient client = PumaClient.builder().baseUrl(stub.base()).token("t")
                        .maxAttempts(3).requestTimeout(Duration.ofSeconds(5)).build()) {
                    try {
                        client.ask(PNG, "a.png", "q", Strategy.STAGED_AGENT);
                    } catch (Throwable ignored) {
                    }
                    int posts = stub.count("POST", "/api/v1/questions");
                    check("POST " + status + " still exactly 1 request (got " + posts + ")", posts == 1, "");
                }
            }
            try (Stub stub = new Stub()) {
                stub.handler = (m, p) -> new Resp(status, "{}");
                try (PumaClient client = PumaClient.builder().baseUrl(stub.base()).token("t")
                        .maxAttempts(3).requestTimeout(Duration.ofSeconds(5)).build()) {
                    try {
                        client.history();
                    } catch (Throwable ignored) {
                    }
                    int gets = stub.count("GET", "/api/v1/questions");
                    check("GET " + status + " still retried 3 times (got " + gets + ")", gets == 3, "");
                }
            }
        }
        try (Stub stub = new Stub()) {
            stub.handler = (m, p) -> new Resp(503, "{}");
            try (PumaClient client = PumaClient.builder().baseUrl(stub.base()).token("t")
                    .maxAttempts(3).requestTimeout(Duration.ofSeconds(5)).build()) {
                try {
                    client.deleteQuestion("abc");
                } catch (Throwable ignored) {
                }
                int dels = stub.count("DELETE", "/api/v1/questions/abc");
                check("DELETE 503 still retried 3 times (got " + dels + ")", dels == 3, "");
            }
        }
    }

    // ------------------------------------------------- (b) non-JSON / wrong shape
    static void criterionB() throws Exception {
        System.out.println("== 6(b) non-JSON and structurally-wrong JSON must surface as SDK exceptions ==");
        String[][] cases = {
                {"GET", "/api/v1/questions", "history", "<<< this is not json at all >>>"},
                {"GET", "/api/v1/questions", "history", "{\"items\":\"not-an-array\",\"total\":\"x\"}"},
                {"GET", "/api/v1/questions", "history", "{\"items\":[{\"abstained\":\"yes\"}],\"total\":1}"},
                {"GET", "/api/v1/auth/me", "me", "{\"authenticated\":\"maybe\"}"},
                {"GET", "/api/v1/auth/me", "me", "not json"},
                {"GET", "/api/v1/health", "health", "{\"status\":42,\"service\":[],\"pipeline\":3}"},
                {"GET", "/api/v1/strategies", "strategies", "{\"strategies\":[{\"requires_measurement_weights\":\"nope\"}]}"},
                {"GET", "/api/v1/datasets", "datasets", "[]"},
        };
        for (String[] c : cases) {
            try (Stub stub = new Stub()) {
                stub.handler = (m, p) -> new Resp(200, c[3]);
                try (PumaClient client = PumaClient.builder().baseUrl(stub.base()).token("t")
                        .maxAttempts(1).requestTimeout(Duration.ofSeconds(5)).build()) {
                    Throwable caught = null;
                    try {
                        switch (c[2]) {
                            case "history" -> client.history();
                            case "me" -> client.me();
                            case "health" -> client.health();
                            case "strategies" -> client.strategies();
                            case "datasets" -> client.datasets();
                            default -> throw new IllegalStateException();
                        }
                    } catch (Throwable t) {
                        caught = t;
                    }
                    boolean sdkType = caught instanceof PumaTransportException || caught instanceof PumaApiException;
                    check(c[2] + " <- " + trim(c[3]) + " => SDK exception (got " + cls(caught) + ")", sdkType, "");
                    check(c[2] + " top-level is not a Jackson type (got " + cls(caught) + ")",
                            caught != null && caught.getClass().getName().startsWith("org.puma.sdk."), "");
                    System.out.println("     " + describe(caught));
                }
            }
        }
    }

    // ------------------------------------------------------- (c) persistent 401
    static void criterionC() throws Exception {
        System.out.println("== 6(c) persistent 401 must fail in bounded attempts ==");
        try (Stub stub = new Stub()) {
            final AtomicInteger tokenCalls = new AtomicInteger();
            stub.handler = (m, p) -> {
                if (p.equals("/api/v1/auth/token")) {
                    tokenCalls.incrementAndGet();
                    return new Resp(200, "{\"email\":\"x@stu.pku.edu.cn\",\"token\":\"tok-" + tokenCalls.get()
                            + "\",\"token_type\":\"Bearer\",\"expires_at\":\"2030-01-01T00:00:00Z\",\"policy\":\"p\"}");
                }
                return new Resp(401, "{\"detail\":\"nope\",\"code\":\"unauthorized\",\"status\":401}");
            };
            try (PumaClient client = PumaClient.builder().baseUrl(stub.base()).email("x@stu.pku.edu.cn")
                    .maxAttempts(5).requestTimeout(Duration.ofSeconds(5)).build()) {
                long t0 = System.nanoTime();
                Throwable caught = null;
                try {
                    client.history();
                } catch (Throwable t) {
                    caught = t;
                }
                long ms = (System.nanoTime() - t0) / 1_000_000;
                int tokens = stub.count("POST", "/api/v1/auth/token");
                int questions = stub.count("GET", "/api/v1/questions");
                System.out.println("     token calls=" + tokens + " question calls=" + questions
                        + " total=" + stub.total() + " elapsedMs=" + ms + " thrown " + describe(caught));
                check("thrown is PumaApiException(401) (got " + describe(caught) + ")",
                        caught instanceof PumaApiException api && api.status() == 401, "");
                check("bounded: total requests <= 8 (got " + stub.total() + ")", stub.total() <= 8, "");
                check("bounded: elapsed < 10s (got " + ms + "ms)", ms < 10_000, "");
                check("token endpoint called at most twice (got " + tokens + ")", tokens <= 2, "");
            }
        }
        // token endpoint itself 401s forever
        try (Stub stub = new Stub()) {
            stub.handler = (m, p) -> new Resp(401, "{\"detail\":\"nope\",\"code\":\"unauthorized\",\"status\":401}");
            try (PumaClient client = PumaClient.builder().baseUrl(stub.base()).email("x@stu.pku.edu.cn")
                    .maxAttempts(5).requestTimeout(Duration.ofSeconds(5)).build()) {
                Throwable caught = null;
                try {
                    client.history();
                } catch (Throwable t) {
                    caught = t;
                }
                System.out.println("     token endpoint 401 -> total=" + stub.total() + " thrown " + describe(caught));
                check("token endpoint 401 -> bounded total <= 4 (got " + stub.total() + ")", stub.total() <= 4, "");
                check("token endpoint 401 -> PumaApiException(401) (got " + describe(caught) + ")",
                        caught instanceof PumaApiException api && api.status() == 401, "");
            }
        }
    }

    // -------------------------------------------------- (d) multipart injection
    static void criterionD() throws Exception {
        System.out.println("== 6(d) multipart filename with quote + CRLF must not inject ==");
        try (Stub stub = new Stub()) {
            stub.handler = (m, p) -> new Resp(201, "{\"id\":\"1\"}");
            try (PumaClient client = PumaClient.builder().baseUrl(stub.base()).token("t")
                    .maxAttempts(1).requestTimeout(Duration.ofSeconds(5)).build()) {
                String evil = "evil\".png\"\r\nX-Injected: yes\r\n"
                        + "Content-Disposition: form-data; name=\"pwned\"\r\n\r\nINJECTED-BODY";
                try {
                    client.ask(PNG, evil, "hello", Strategy.STAGED_AGENT);
                } catch (Throwable ignored) {
                    // the point is the request that was sent
                }
                Rec rec = stub.last("POST", "/api/v1/questions");
                String body = rec == null ? "" : rec.body;
                String ct = rec == null ? "" : rec.contentType;
                System.out.println("     content-type: " + ct);
                System.out.println("     body (escaped): " + body.replace("\r", "\\r").replace("\n", "\\n"));
                String boundary = ct == null ? "" : ct.replaceAll(".*boundary=", "");
                List<String> names = partNames(body, boundary);
                int injectedHeaders = headerLinesStartingWith(body, boundary, "X-Injected");
                System.out.println("     parsed parts: " + names + " injectedHeaderLines=" + injectedHeaders);
                check("structurally exactly 3 parts (got " + names.size() + ")", names.size() == 3, "");
                check("part names are question/strategy/image (got " + names + ")",
                        names.equals(List.of("question", "strategy", "image")), "");
                check("no header line starts with 'X-Injected:' (got " + injectedHeaders + ")",
                        injectedHeaders == 0, "");
                check("no part is named pwned (got " + names + ")", !names.contains("pwned"), "");
                check("exactly 3 opening + 1 closing boundary (got " + count(body, "--" + boundary) + ")",
                        count(body, "--" + boundary) == 4, "");
                check("every boundary delimiter is on its own line",
                        body.startsWith("--" + boundary + "\r\n")
                                && body.endsWith("\r\n--" + boundary + "--\r\n"), "");
                String fileHeader = body.substring(body.lastIndexOf("name=\"image\""));
                check("filename value contains no CR or LF",
                        !fileHeader.substring(0, fileHeader.indexOf("\r\n")).contains("\r"), "");
                check("filename quoting balanced (4 quotes after name=\"image\")",
                        count(fileHeader.substring(0, fileHeader.indexOf("\r\n")), "\"") == 4, "");
            }
        }
        // same trick through the question field value (values are written unescaped)
        try (Stub stub = new Stub()) {
            stub.handler = (m, p) -> new Resp(201, "{\"id\":\"1\"}");
            try (PumaClient client = PumaClient.builder().baseUrl(stub.base()).token("t")
                    .maxAttempts(1).requestTimeout(Duration.ofSeconds(5)).build()) {
                String question = "line1\r\nContent-Disposition: form-data; name=\"pwned2\"\r\n\r\nINJECTED2";
                try {
                    client.ask(PNG, "ok.png", question, Strategy.STAGED_AGENT);
                } catch (Throwable ignored) {
                }
                Rec rec = stub.last("POST", "/api/v1/questions");
                String body = rec == null ? "" : rec.body;
                System.out.println("     question-value body (escaped): "
                        + body.replace("\r", "\\r").replace("\n", "\\n"));
                boolean injected = body.contains("name=\"pwned2\"");
                System.out.println("     raw CRLF inside the question value reaches the wire: " + injected
                        + " (boundary is a fresh random UUID, so it cannot be guessed)");
            }
        }
    }

    static int count(String haystack, String needle) {
        if (needle.isEmpty()) {
            return -1;
        }
        int n = 0;
        int i = 0;
        while ((i = haystack.indexOf(needle, i)) >= 0) {
            n++;
            i += needle.length();
        }
        return n;
    }

    /** Structurally split a multipart body on its boundary and return each part's name. */
    static List<String> partNames(String body, String boundary) {
        List<String> names = new ArrayList<>();
        if (boundary.isEmpty()) {
            return names;
        }
        String[] chunks = body.split(java.util.regex.Pattern.quote("--" + boundary), -1);
        for (int i = 1; i < chunks.length - 1; i++) {
            String chunk = chunks[i];
            if (chunk.startsWith("\r\n")) {
                chunk = chunk.substring(2);
            }
            int split = chunk.indexOf("\r\n\r\n");
            String headers = split < 0 ? chunk : chunk.substring(0, split);
            String name = "";
            for (String line : headers.split("\r\n", -1)) {
                java.util.regex.Matcher m = java.util.regex.Pattern
                        .compile("^Content-Disposition:\\s*form-data;\\s*name=\"([^\"]*)\"").matcher(line);
                if (m.find()) {
                    name = m.group(1);
                }
            }
            names.add(name);
        }
        return names;
    }

    /** Count header lines (inside part headers, not part bodies) that start with the given prefix. */
    static int headerLinesStartingWith(String body, String boundary, String prefix) {
        int n = 0;
        if (boundary.isEmpty()) {
            return 0;
        }
        String[] chunks = body.split(java.util.regex.Pattern.quote("--" + boundary), -1);
        for (int i = 1; i < chunks.length - 1; i++) {
            String chunk = chunks[i];
            if (chunk.startsWith("\r\n")) {
                chunk = chunk.substring(2);
            }
            int split = chunk.indexOf("\r\n\r\n");
            String headers = split < 0 ? chunk : chunk.substring(0, split);
            for (String line : headers.split("\r\n", -1)) {
                if (line.startsWith(prefix)) {
                    n++;
                }
            }
        }
        return n;
    }

    static String cls(Throwable t) {
        return t == null ? "<no exception>" : t.getClass().getName();
    }

    static String describe(Throwable t) {
        if (t == null) {
            return "<no exception>";
        }
        String extra = "";
        if (t instanceof PumaApiException api) {
            extra = " status=" + api.status() + " code=" + api.code();
        }
        String cause = t.getCause() == null ? "" : " cause=" + t.getCause().getClass().getName();
        return t.getClass().getSimpleName() + extra + cause + " msg=" + t.getMessage();
    }

    static String trim(String s) {
        String single = s.replace("\r", "\\r").replace("\n", "\\n");
        return single.length() > 46 ? single.substring(0, 46) + "..." : single;
    }
}
