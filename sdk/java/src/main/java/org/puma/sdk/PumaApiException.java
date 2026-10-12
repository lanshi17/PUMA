package org.puma.sdk;

/**
 * A non-2xx answer from the backend. {@code code} is the stable machine-readable value published in
 * the OpenAPI document; {@code detail} is a human-readable message. Prefer switching on {@code code}.
 */
public class PumaApiException extends RuntimeException {
    private final int status;
    private final String code;

    public PumaApiException(int status, String code, String detail) {
        super(detail == null || detail.isBlank() ? "PUMA request failed with HTTP " + status : detail);
        this.status = status;
        this.code = code == null ? "" : code;
    }

    public int status() {
        return status;
    }

    public String code() {
        return code;
    }

    /** True when the caller is not (or no longer) authenticated; a fresh token may help. */
    public boolean isUnauthorized() {
        return status == 401;
    }

    /** True when the presented mailbox is not an eligible student education address. */
    public boolean isIneligibleEmail() {
        return "ineligible_email".equals(code);
    }

    /** True for retryable server-side or upstream failures. */
    public boolean isTransient() {
        return status == 429 || status >= 500;
    }
}
