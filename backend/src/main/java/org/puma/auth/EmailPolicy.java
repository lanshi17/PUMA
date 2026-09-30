package org.puma.auth;

import java.util.List;
import java.util.Locale;
import java.util.regex.Pattern;
import org.puma.api.ApiErrorCode;
import org.puma.api.ApiException;
import org.springframework.stereotype.Service;

/**
 * Decides whether a mailbox may use this service.
 *
 * <p>By default access is granted only to student mailboxes at education domains, which in practice
 * means the local part living under a student label, for example {@code zhang@stu.pku.edu.cn} or
 * {@code a.smith@stu.ucl.ac.uk}. Personal mailboxes on the same campus ({@code zhang@pku.edu.cn})
 * are not eligible. An operator can replace the generic rule with an explicit
 * {@code PUMA_AUTH_ALLOWED_EMAIL_DOMAINS} allowlist for institutions that do not use this naming.
 */
@Service
public class EmailPolicy {
    private static final int MAX_EMAIL_LENGTH = 254;
    private static final int MAX_LOCAL_LENGTH = 64;
    private static final Pattern LOCAL_PART = Pattern.compile("^[A-Za-z0-9!#$%&'*+/=?^_`{|}~.-]+$");
    private static final Pattern DOMAIN_LABEL = Pattern.compile("^[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?$");
    /** Education markers in the registrable part: {@code .edu}, {@code .edu.cn}, {@code .ac.uk}. */
    private static final List<String> EDUCATION_LABELS = List.of("edu", "ac");

    private final AuthProperties properties;

    public EmailPolicy(AuthProperties properties) {
        this.properties = properties;
    }

    /** Lower-cases and validates the mailbox shape; rejects anything unusable as 400. */
    public String normalize(String raw) {
        String email = raw == null ? "" : raw.trim().toLowerCase(Locale.ROOT);
        if (email.isEmpty() || email.length() > MAX_EMAIL_LENGTH
                || email.chars().anyMatch(Character::isISOControl)) {
            throw malformed();
        }
        int at = email.indexOf('@');
        if (at <= 0 || at != email.lastIndexOf('@') || at == email.length() - 1) {
            throw malformed();
        }
        String local = email.substring(0, at);
        String domain = email.substring(at + 1);
        if (local.length() > MAX_LOCAL_LENGTH || !LOCAL_PART.matcher(local).matches()
                || local.startsWith(".") || local.endsWith(".") || local.contains("..")) {
            throw malformed();
        }
        String[] labels = domain.split("\\.", -1);
        if (labels.length < 2) {
            throw malformed();
        }
        for (String label : labels) {
            if (!DOMAIN_LABEL.matcher(label).matches()) {
                throw malformed();
            }
        }
        if (labels[labels.length - 1].length() < 2) {
            throw malformed();
        }
        return email;
    }

    public boolean isEligible(String email) {
        String domain = email.substring(email.indexOf('@') + 1);
        List<String> allowed = properties.allowedDomains();
        if (!allowed.isEmpty()) {
            return allowed.stream()
                    .anyMatch(suffix -> domain.equals(suffix) || domain.endsWith("." + suffix));
        }
        if (properties.requireEducationDomain() && !isEducationDomain(domain)) {
            return false;
        }
        return studentLabels(domain).stream()
                .anyMatch(label -> properties.studentPrefixes().stream().anyMatch(label::startsWith));
    }

    /** Throws 403 when a well-formed mailbox is not a student education address. */
    public void requireEligible(String email) {
        if (!isEligible(email)) {
            throw new ApiException(403, ApiErrorCode.INELIGIBLE_EMAIL,
                    "Access is limited to student mailboxes at education domains"
                            + " (for example zhang@stu.pku.edu.cn)");
        }
    }

    private static boolean isEducationDomain(String domain) {
        String[] labels = domain.split("\\.", -1);
        return EDUCATION_LABELS.contains(labels[labels.length - 1])
                || EDUCATION_LABELS.contains(labels[labels.length - 2]);
    }

    /**
     * Labels that can carry the student marker: everything except the registrable domain
     * ({@code pku.edu.cn}), so {@code stu.pku.edu.cn} qualifies and {@code pku.edu.cn} does not.
     */
    private static List<String> studentLabels(String domain) {
        String[] labels = domain.split("\\.", -1);
        return List.of(labels).subList(0, Math.max(0, labels.length - 2));
    }

    private static ApiException malformed() {
        return new ApiException(400, ApiErrorCode.INVALID_REQUEST, "A valid email address is required");
    }
}
