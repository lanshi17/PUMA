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

    @org.springframework.beans.factory.annotation.Autowired
    public TokenService(AuthProperties properties, ObjectMapper mapper, RevocationStore revocations,
            TokenLedger ledger) {
        this(properties, mapper);
        this.revocations = revocations;
        this.ledger = ledger;
    }

    /** Two-argument form: no revocation store, used by tests and by callers that do not need it. */
    public TokenService(AuthProperties properties, ObjectMapper mapper) {
        this.properties = properties;
        this.mapper = mapper;
        byte[] secret = properties.secret() == null || properties.secret().isBlank()
                ? randomSecret()
                : properties.secret().getBytes(StandardCharsets.UTF_8);
        this.key = new SecretKeySpec(secret, "HmacSHA256");
    }

    private RevocationStore revocations = RevocationStore.none();
    private TokenLedger ledger = TokenLedger.none();

    public record Issued(String token, String email, Instant expiresAt, String policy) {
    }

    /** A token that decoded, verified and was not revoked. */
    public record Verified(String subject, String jti, Instant expiresAt) {
    }

    public Issued issue(String email, Instant now) {
        Instant expiresAt = now.plusSeconds(properties.tokenTtlDays() * 86_400L);
        String policy = properties.policyFingerprint();
        Map<String, Object> claims = new LinkedHashMap<>();
        claims.put("iss", ISSUER);
        claims.put("sub", email);
        claims.put("iat", now.getEpochSecond());
        claims.put("exp", expiresAt.getEpochSecond());
        String jti = UUID.randomUUID().toString();
        claims.put("jti", jti);
        claims.put("pol", policy);
        String payload = ENCODER.encodeToString(
                mapper.writeValueAsBytes(claims));
        String signingInput = ENCODED_HEADER + "." + payload;
        if (revocations.enabled()) {
            // Outstanding tokens are only worth tracking when they can be revoked (SPEC F14).
            ledger.record(jti, email, now, expiresAt);
        }
        return new Issued(signingInput + "." + ENCODER.encodeToString(sign(signingInput)), email, expiresAt, policy);
    }

    /** Returns the mailbox carried by the token, or throws 401. */
    public String verify(String token, Instant now) {
        return verifyDetailed(token, now).subject();
    }

    /**
     * Full result of verifying a token: the mailbox, the token id (so it can be revoked) and the
     * instant it would expire (so the revocation record knows when it becomes irrelevant).
     *
     * <p>{@code jti} is now <em>required</em> (SPEC F13): every token this service issues carries one,
     * and a token without an id could not be revoked, so accepting it would be a hole dressed as
     * backwards compatibility.
     */
    public Verified verifyDetailed(String token, Instant now) {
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
                || !claims.path("sub").isTextual()
                || !claims.path("exp").isNumber()
                || !claims.path("iat").isNumber()) {
            throw unauthorized();
        }
        String subject = claims.path("sub").asString("");
        String jti = claims.path("jti").asString("");
        long expiresAt = claims.path("exp").asLong(0);
        long issuedAt = claims.path("iat").asLong(0);
        long nowSeconds = now.getEpochSecond();
        if (!isPlausibleCallerIdentity(subject)
                || !claims.path("jti").isTextual()
                || jti.isBlank()
                || jti.length() > 64
                || expiresAt <= nowSeconds
                || issuedAt > nowSeconds + CLOCK_SKEW_SECONDS) {
            throw unauthorized();
        }
        if (revocations.isRevoked(jti)) {
            throw unauthorized();
        }
        return new Verified(subject, jti, Instant.ofEpochSecond(expiresAt));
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

    /** 邮箱两个部分里不允许出现的字符：它们既不是真实邮箱语法，又常出现在注入载荷里。 */
    private static final String FORBIDDEN_IN_IDENTITY = "<>\";:,()[]\\";

    /**
     * `sub` 必须看起来就是一个邮箱身份（**形状卫生**，不是安全边界）。
     *
     * <p>为什么不用 `isBlank()`：它只认 {@link Character#isWhitespace}，**不认 NBSP(U+00A0)、零宽
     * 字符等**，于是 `sub` 为 NBSP 时能拿到一个 `authenticated: true` 的壳身份（独立验证者 N3）。
     *
     * <p>这条规则**故意只做形状**，不复用 {@code EmailPolicy}：完整身份策略在**签发**侧把关，
     * 校验侧再判一次只会把两处策略耦在一起。但它必须与签发侧语法**同向**，否则会出现"能登录、
     * 之后每个请求 401"——`TokenServicePropertyTest` 里有一条"签发→校验往返"属性测试专门守这件事
     * （含**无点域名**的白名单配置，所以这里**不要求**域名含点）。
     *
     * <p>仍然要记住的残留风险：持有签名密钥的人可以签出任意**形态合法**的身份 —— 那是密钥管理
     * 问题，不是这里的边界（独立验证者 N8 的怪形态也只在这个威胁模型下才需要收紧）。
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
            if (character < 0x21 || character > 0x7E || FORBIDDEN_IN_IDENTITY.indexOf(character) >= 0) {
                return false;
            }
        }
        String local = subject.substring(0, at);
        String domain = subject.substring(at + 1);
        if (local.startsWith(".") || local.endsWith(".") || local.contains("..")) {
            return false;
        }
        // 域名允许没有点（白名单里可能就是个内网域），但有点时不允许空标签、不允许标签首尾是 `-`。
        for (String label : domain.split("\\.", -1)) {
            if (label.isEmpty() || label.startsWith("-") || label.endsWith("-")) {
                return false;
            }
        }
        return true;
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
