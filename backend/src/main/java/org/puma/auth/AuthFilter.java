package org.puma.auth;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Set;
import org.puma.api.ApiErrorCode;
import org.puma.api.ApiException;
import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;
import org.springframework.web.util.UrlPathHelper;
import tools.jackson.databind.ObjectMapper;

/**
 * Bearer authentication for every {@code /api} route.
 *
 * <p>A token, when presented, is always verified - an invalid one fails even where authentication
 * is not required, so a client never silently loses its identity. Only the two token endpoints and
 * the health probe are anonymous.
 *
 * <p>The path used for both decisions is the <em>decoded</em> application path (see {@link
 * #path(HttpServletRequest)}), because Spring routes on the decoded path while {@code
 * getRequestURI()} is raw; mixing the two is how a percent-encoded {@code /api} prefix used to skip
 * this filter entirely (independent-verifier finding D1).
 */
@Component
@Order(Ordered.HIGHEST_PRECEDENCE + 100)
public class AuthFilter extends OncePerRequestFilter {
    private static final Set<String> ANONYMOUS_PATHS =
            Set.of("/api/v1/health", "/api/v1/auth/token", "/api/v1/auth/policy", "/api/v1/auth/challenge");
    private static final String PREFIX = "Bearer ";

    private final AuthProperties properties;
    private final TokenService tokens;
    private final ObjectMapper mapper;

    public AuthFilter(AuthProperties properties, TokenService tokens, ObjectMapper mapper) {
        this.properties = properties;
        this.tokens = tokens;
        this.mapper = mapper;
    }

    @Override
    protected boolean shouldNotFilter(HttpServletRequest request) {
        if ("OPTIONS".equals(request.getMethod())) {
            return true;
        }
        String path = path(request);
        return !path.startsWith("/api/") || ANONYMOUS_PATHS.contains(path);
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
            throws ServletException, IOException {
        String header = request.getHeader("Authorization");
        TokenService.Verified verified = null;
        try {
            if (header == null || header.isBlank()) {
                if (properties.required()) {
                    throw TokenService.unauthorized();
                }
            } else {
                if (!header.regionMatches(true, 0, PREFIX, 0, PREFIX.length())) {
                    throw TokenService.unauthorized();
                }
                verified = tokens.verifyDetailed(header.substring(PREFIX.length()).trim(), Instant.now());
            }
        } catch (ApiException exception) {
            unauthorized(response, exception);
            return;
        }
        if (verified != null) {
            request.setAttribute(Caller.ATTRIBUTE, verified.subject());
            request.setAttribute(Caller.JTI_ATTRIBUTE, verified.jti());
            request.setAttribute(Caller.EXPIRES_ATTRIBUTE, verified.expiresAt());
        }
        chain.doFilter(request, response);
    }

    private void unauthorized(HttpServletResponse response, ApiException exception) throws IOException {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("detail", exception.getMessage());
        body.put("code", ApiErrorCode.UNAUTHORIZED);
        body.put("status", 401);
        response.setStatus(401);
        response.setHeader("WWW-Authenticate", "Bearer realm=\"puma\", error=\"invalid_token\"");
        response.setContentType("application/json");
        response.setCharacterEncoding("UTF-8");
        response.getWriter().write(mapper.writeValueAsString(body));
    }

    /**
     * The <em>decoded</em>, application-relative path - i.e. the same string Spring uses to choose a
     * handler.
     *
     * <p>Why this is not just cosmetic (independent-verifier finding D1, SPEC F1): {@code
     * getRequestURI()} returns the <em>raw</em> path, so an attacker who percent-encodes any letter of
     * the {@code /api} prefix makes the filter's prefix test fail while Spring still routes to the
     * decoded path - the whole filter is skipped and every private route becomes anonymous ({@code GET
     * /%61pi/v1/questions} returned 200 without a token, and a garbage bearer token was silently
     * ignored on such paths). Decoding here keeps the filter's view identical to the router's view;
     * {@code AuthFilterPathTest} pins that with a real servlet container.
     */
    private static String path(HttpServletRequest request) {
        return normalize(UrlPathHelper.defaultInstance.getPathWithinApplication(request));
    }

    /**
     * Reduces a path to the shape the router actually matches on: path parameters removed, repeated
     * slashes collapsed, {@code .}/{@code ..} segments resolved, trailing slash dropped.
     *
     * <p>Decoding alone (D1) is not enough, because the container normalises *more* than it decodes:
     * Tomcat strips {@code ;...} path parameters and collapses {@code //} and {@code /./} before it
     * maps a request to a handler, while {@link UrlPathHelper} only decodes. Skipping the filter on a
     * path that merely *looks* unlike {@code /api/...} while the router still treats it as that route
     * is exactly the D1 class of bug, so the decision now uses the normalised shape. Normalising can
     * only make a path *more* likely to be treated as private (the permissive branch is the three
     * exact anonymous paths), so it cannot open a hole.
     */
    private static String normalize(String raw) {
        StringBuilder normalized = new StringBuilder(raw.length());
        for (String segment : raw.split("/", -1)) {
            int parameter = segment.indexOf(';');
            String clean = parameter < 0 ? segment : segment.substring(0, parameter);
            if (clean.isEmpty() || ".".equals(clean)) {
                continue;
            }
            if ("..".equals(clean)) {
                // 回退一段；回到空缓冲就停在根（不允许越过根，越界时 Tomcat 自己会 400）。
                normalized.setLength(Math.max(0, normalized.lastIndexOf("/")));
                continue;
            }
            normalized.append('/').append(clean);
        }
        return normalized.isEmpty() ? "/" : normalized.toString();
    }

    /** Exposed for the OpenAPI drift test: the only routes reachable without a token. */
    public static Set<String> anonymousPaths() {
        return Set.copyOf(ANONYMOUS_PATHS);
    }
}
