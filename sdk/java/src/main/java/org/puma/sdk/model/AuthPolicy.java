package org.puma.sdk.model;

import java.util.List;

/**
 * Answer of {@code GET /api/v1/auth/policy}: the mailbox rule this deployment enforces, so a client
 * can tell its users which address to use before attempting a token.
 */
public record AuthPolicy(Boolean requireEducationDomain, List<String> studentLabelPrefixes,
        List<String> allowedEmailDomains, Integer tokenTtlDays) {
}
