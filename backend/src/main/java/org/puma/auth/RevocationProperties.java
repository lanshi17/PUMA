package org.puma.auth;

import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * Revocation switch. Kept as a separate configuration class (not a record) so that the existing
 * {@link AuthProperties} record keeps its shape - the old call sites and tests stay untouched
 * (SPEC M2), and binding stays obvious for a boolean that must default to "on".
 */
@ConfigurationProperties(prefix = "puma.auth")
public class RevocationProperties {
    /** When false, tokens cannot be revoked and the revoke endpoint reports 503 instead of lying. */
    private boolean revocationEnabled = true;

    public boolean isRevocationEnabled() {
        return revocationEnabled;
    }

    public void setRevocationEnabled(boolean revocationEnabled) {
        this.revocationEnabled = revocationEnabled;
    }
}
