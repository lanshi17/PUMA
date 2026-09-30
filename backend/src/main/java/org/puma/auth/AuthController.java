package org.puma.auth;

import jakarta.servlet.http.HttpServletRequest;
import java.time.Instant;
import java.util.List;
import org.puma.api.ApiErrorCode;
import org.puma.api.ApiException;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * Entry point of the access flow: a client proves which student mailbox it belongs to and receives
 * a bearer token used by every other route.
 *
 * <p>Depending on {@code puma.auth.ownership.mode} the mailbox is either taken at face value
 * ({@code off}, the default) or must be proven with a one-time code delivered to it ({@code code}).
 * Tokens can be revoked afterwards (SPEC C): {@code scope=token} kills the presented one,
 * {@code scope=mailbox} kills every token of that mailbox.
 */
@RestController
@RequestMapping("/api/v1/auth")
public class AuthController {
    private final EmailPolicy policy;
    private final TokenService tokens;
    private final AuthProperties properties;
    private final RevocationStore revocations;
    private final OwnershipProperties ownership;
    private final ChallengeService challenges;

    public AuthController(EmailPolicy policy, TokenService tokens, AuthProperties properties,
            RevocationStore revocations, OwnershipProperties ownership, ChallengeService challenges) {
        this.policy = policy;
        this.tokens = tokens;
        this.properties = properties;
        this.revocations = revocations;
        this.ownership = ownership;
        this.challenges = challenges;
    }

    public record TokenRequest(String email, String code) {
    }

    public record ChallengeRequest(String email) {
    }

    public record ChallengeResponse(String email, String expires_at, String delivery) {
    }

    public record RevokeRequest(String scope) {
    }

    public record RevokeResponse(int revoked, String scope) {
    }

    public record TokenResponse(String email, String token, String token_type, String expires_at, String policy) {
    }

    public record PolicyResponse(boolean require_education_domain, List<String> student_label_prefixes,
            List<String> allowed_email_domains, int token_ttl_days) {
    }

    public record MeResponse(String email, boolean authenticated, String policy) {
    }

    @PostMapping("/token")
    public TokenResponse token(@RequestBody TokenRequest request) {
        String email = policy.normalize(request == null ? null : request.email());
        policy.requireEligible(email);
        if (ownership.codeRequired()) {
            // Ownership is proven against the same normalized mailbox the token is issued to, so a
            // code for one mailbox can never unlock another (SPEC F17).
            challenges.consume(email, request == null ? null : request.code(), Instant.now());
        }
        TokenService.Issued issued = tokens.issue(email, Instant.now());
        return new TokenResponse(issued.email(), issued.token(), "Bearer", issued.expiresAt().toString(),
                issued.policy());
    }

    /**
     * Starts the mailbox-ownership flow. Anonymous on purpose (the caller has no token yet), but it
     * runs exactly the same eligibility checks as {@code /token}, so it is not a new way to probe
     * which mailboxes exist (F18). The code is never echoed - it only leaves through mail.
     */
    @PostMapping("/challenge")
    public ResponseEntity<ChallengeResponse> challenge(@RequestBody ChallengeRequest request) {
        if (!ownership.codeRequired()) {
            throw new ApiException(400, ApiErrorCode.INVALID_REQUEST,
                    "mailbox ownership verification is disabled; POST /api/v1/auth/token directly");
        }
        String email = policy.normalize(request == null ? null : request.email());
        policy.requireEligible(email);
        ChallengeService.Issued issued = challenges.issue(email, Instant.now());
        return ResponseEntity.status(202)
                .body(new ChallengeResponse(issued.email(), issued.expiresAt().toString(), "email"));
    }

    /**
     * Revokes the caller's own token (or every token of its mailbox). The identity comes from the
     * token only: any {@code email}/{@code sub} in the body is ignored, so this can never be used to
     * log somebody else out (SPEC F14).
     */
    @PostMapping("/revoke")
    public RevokeResponse revoke(HttpServletRequest request, @RequestBody(required = false) RevokeRequest body) {
        if (!revocations.enabled()) {
            throw new ApiException(503, ApiErrorCode.UPSTREAM_UNAVAILABLE,
                    "token revocation is disabled on this deployment");
        }
        String scope = body == null || body.scope() == null || body.scope().isBlank()
                ? "token" : body.scope().trim();
        if (!"token".equals(scope) && !"mailbox".equals(scope)) {
            throw new ApiException(400, ApiErrorCode.INVALID_REQUEST, "scope must be 'token' or 'mailbox'");
        }
        Caller caller = Caller.of(request);
        if (!caller.authenticated()) {
            throw TokenService.unauthorized();
        }
        int revoked = "mailbox".equals(scope)
                ? revocations.revokeAll(caller.email())
                : revocations.revoke(caller.jti(), caller.email(), Caller.expiresAt(request));
        return new RevokeResponse(revoked, scope);
    }

    @GetMapping("/me")
    public MeResponse me(HttpServletRequest request) {
        Caller caller = Caller.of(request);
        boolean authenticated = !Caller.ANONYMOUS.equals(caller.email());
        return new MeResponse(authenticated ? caller.email() : null, authenticated,
                properties.policyFingerprint());
    }

    @GetMapping("/policy")
    public PolicyResponse policy() {
        return new PolicyResponse(properties.requireEducationDomain(), properties.studentPrefixes(),
                properties.allowedDomains(), properties.tokenTtlDays());
    }
}
