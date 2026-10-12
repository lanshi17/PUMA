package org.puma.auth;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.time.Instant;
import java.util.Base64;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import org.puma.api.ApiErrorCode;
import org.puma.api.ApiException;
import org.springframework.stereotype.Service;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

/**
 * Issues and verifies compact HS256 bearer tokens. Tokens are self-contained: they carry the
 * mailbox, the issuing policy fingerprint and an expiry, so no session table is required and a
 * policy change invalidates every previously issued token.
 */
@Service
public class TokenService {
    private static final String ISSUER = "puma";
    private static final int MAX_TOKEN_LENGTH = 4096;
    private static final long CLOCK_SKEW_SECONDS = 60;
    private static final Base64.Encoder ENCODER = Base64.getUrlEncoder().withoutPadding();
    private static final Base64.Decoder DECODER = Base64.getUrlDecoder();
    private static final String ENCODED_HEADER = ENCODER.encodeToString(
            "{\"alg\":\"HS256\",\"typ\":\"JWT\"}".getBytes(StandardCharsets.UTF_8));

    private final AuthProperties properties;
    private final ObjectMapper mapper;
    private final SecretKeySpec key;

    public TokenService(AuthProperties properties, ObjectMapper mapper) {
        this.properties = properties;
        this.mapper = mapper;
        byte[] secret = properties.secret() == null || properties.secret().isBlank()
                ? randomSecret()
                : properties.secret().getBytes(StandardCharsets.UTF_8);
        this.key = new SecretKeySpec(secret, "HmacSHA256");
    }

    public record Issued(String token, String email, Instant expiresAt, String policy) {
    }

    public Issued issue(String email, Instant now) {
        Instant expiresAt = now.plusSeconds(properties.tokenTtlDays() * 86_400L);
        String policy = properties.policyFingerprint();
        Map<String, Object> claims = new LinkedHashMap<>();
        claims.put("iss", ISSUER);
        claims.put("sub", email);
        claims.put("iat", now.getEpochSecond());
        claims.put("exp", expiresAt.getEpochSecond());
        claims.put("jti", UUID.randomUUID().toString());
        claims.put("pol", policy);
        String payload = ENCODER.encodeToString(
                mapper.writeValueAsBytes(claims));
        String signingInput = ENCODED_HEADER + "." + payload;
        return new Issued(signingInput + "." + ENCODER.encodeToString(sign(signingInput)), email, expiresAt, policy);
    }

    /** Returns the mailbox carried by the token, or throws 401. */
    public String verify(String token, Instant now) {
        if (token == null || token.isBlank() || token.length() > MAX_TOKEN_LENGTH) {
            throw unauthorized();
        }
        String[] parts = token.split("\\.", -1);
        if (parts.length != 3 || !ENCODED_HEADER.equals(parts[0])) {
            throw unauthorized();
        }
        byte[] presented;
        try {
            presented = DECODER.decode(parts[2]);
        } catch (IllegalArgumentException exception) {
            throw unauthorized();
        }
        if (!MessageDigest.isEqual(sign(parts[0] + "." + parts[1]), presented)) {
            throw unauthorized();
        }
        JsonNode claims;
        try {
            claims = mapper.readTree(DECODER.decode(parts[1]));
        } catch (RuntimeException exception) {
            throw unauthorized();
        }
        // NumericDate 必须是 JSON 数字，且 subject 不能是空串：Jackson 会把 "123" 这样的字符串
        // 强转成数字、把 "" 原样返回，而后者到了 Caller.of 就退化成匿名身份
        // （独立验证者 D3）。两处都收紧成"宁可 401"。
        if (claims == null || !claims.isObject()
                || !ISSUER.equals(claims.path("iss").asString(""))
                || !properties.policyFingerprint().equals(claims.path("pol").asString(""))
                || !claims.path("sub").isTextual()) {
            throw unauthorized();
        }
        String subject = claims.path("sub").asString("");
        long expiresAt = claims.path("exp").asLong(0);
        long issuedAt = claims.path("iat").asLong(0);
        long nowSeconds = now.getEpochSecond();
        if (!isPlausibleCallerIdentity(subject)
                || expiresAt <= nowSeconds
                || issuedAt > nowSeconds + CLOCK_SKEW_SECONDS) {
            throw unauthorized();
        }
        return subject;
    }

    private byte[] sign(String signingInput) {
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(key);
            return mac.doFinal(signingInput.getBytes(StandardCharsets.UTF_8));
        } catch (java.security.GeneralSecurityException exception) {
            throw new IllegalStateException("HS256 signing is unavailable", exception);
        }
    }

    /**
     * `sub` 必须看起来就是一个邮箱身份：可打印 ASCII、恰好一个 `@`、两侧都非空、域名里有点。
     *
     * <p>为什么不用 `isBlank()`：它只认 {@link Character#isWhitespace}，**不认 NBSP(U+00A0)、零宽
     * 字符等**，于是 `sub` 为 NBSP 时能拿到一个 `authenticated: true` 的壳身份（独立验证者 N3）。
     * 这里故意**不**复用 {@code EmailPolicy}：完整身份策略在**签发**时把关（教育域 + 学生标签），
     * 校验侧再判一次只会把两处策略耦在一起；`pol` 指纹已经负责「策略收紧后旧令牌失效」。
     * 仍需记住的残留风险：持有签名密钥的人可以签出任意身份 —— 那是密钥管理问题，不是这里的边界。
     *
     * @param subject 令牌里的 subject 声明
     * @return 是否是一个形态上可信的邮箱身份
     */
    private static boolean isPlausibleCallerIdentity(String subject) {
        if (subject.isEmpty() || subject.length() > 320) {
            return false;
        }
        int at = subject.indexOf('@');
        if (at <= 0 || at != subject.lastIndexOf('@') || at == subject.length() - 1) {
            return false;
        }
        for (int index = 0; index < subject.length(); index++) {
            char character = subject.charAt(index);
            if (character < 0x21 || character > 0x7E) {
                return false;
            }
        }
        String domain = subject.substring(at + 1);
        return domain.indexOf('.') > 0 && !domain.startsWith(".") && !domain.endsWith(".");
    }

    static ApiException unauthorized() {
        return new ApiException(401, ApiErrorCode.UNAUTHORIZED, "A valid bearer token is required");
    }

    private static byte[] randomSecret() {
        byte[] secret = new byte[32];
        new SecureRandom().nextBytes(secret);
        return secret;
    }
}
