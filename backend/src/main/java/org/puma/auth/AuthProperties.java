package org.puma.auth;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Arrays;
import java.util.HexFormat;
import java.util.List;
import java.util.Locale;
import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * Access control configuration. PUMA only issues tokens to student mailboxes at education
 * domains, so the policy that decides eligibility is part of the service configuration and is
 * fingerprinted into every token.
 */
@ConfigurationProperties(prefix = "puma.auth")
public record AuthProperties(
        boolean required,
        String secret,
        int tokenTtlDays,
        boolean requireEducationDomain,
        String studentLabelPrefixes,
        String allowedEmailDomains) {

    private static final int MIN_SECRET_LENGTH = 32;

    public AuthProperties {
        if (tokenTtlDays < 1 || tokenTtlDays > 365) {
            throw new IllegalArgumentException("PUMA_AUTH_TOKEN_TTL_DAYS must be between 1 and 365");
        }
        studentLabelPrefixes = studentLabelPrefixes == null ? "" : studentLabelPrefixes;
        allowedEmailDomains = allowedEmailDomains == null ? "" : allowedEmailDomains;
        if (required) {
            if (secret == null || secret.length() < MIN_SECRET_LENGTH) {
                throw new IllegalArgumentException(
                        "PUMA_AUTH_SECRET must be set to at least " + MIN_SECRET_LENGTH
                                + " characters when authentication is required; generate one with"
                                + " `openssl rand -base64 48`, or set PUMA_AUTH_REQUIRED=false for local-only use");
            }
        }
    }

    /**
     * Student-label <em>prefixes</em> that mark a mailbox as a student account; a label matches when
     * it starts with one of them, so {@code stu}, {@code student}, {@code students} and even {@code
     * stupa} all qualify under the default {@code stu,student}. Matching is deliberately a prefix
     * rule (the previous wording claimed exactness, which the code never did - independent-verifier
     * finding D4); switching to exact labels is a one-line change in {@link EmailPolicy} but it
     * <em>narrows</em> admission, so it is a policy decision, not a bug fix.
     */
    public List<String> studentPrefixes() {
        List<String> configured = split(studentLabelPrefixes);
        return configured.isEmpty() ? List.of("stu", "student") : configured;
    }

    /** Optional explicit domain allowlist; when set it replaces the generic education rule. */
    public List<String> allowedDomains() {
        return split(allowedEmailDomains);
    }

    /**
     * Short fingerprint of the eligibility policy. Tokens carry it so that tightening or
     * loosening the policy immediately invalidates tokens issued under the previous one.
     */
    public String policyFingerprint() {
        String material = String.join("\u0000",
                required ? "required" : "open",
                requireEducationDomain ? "edu" : "any",
                String.join(",", studentPrefixes()),
                String.join(",", allowedDomains()));
        try {
            byte[] digest = MessageDigest.getInstance("SHA-256")
                    .digest(material.getBytes(StandardCharsets.UTF_8));
            return HexFormat.of().formatHex(digest).substring(0, 16);
        } catch (NoSuchAlgorithmException exception) {
            throw new IllegalStateException("SHA-256 is required", exception);
        }
    }

    private static List<String> split(String value) {
        if (value == null || value.isBlank()) {
            return List.of();
        }
        return Arrays.stream(value.split(","))
                .map(entry -> entry.trim().toLowerCase(Locale.ROOT))
                .filter(entry -> !entry.isEmpty())
                .distinct()
                .toList();
    }
}
