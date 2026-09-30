package org.puma.api;

/** Stable machine-readable error codes. Clients should branch on these, not on messages. */
public final class ApiErrorCode {
    public static final String INVALID_REQUEST = "invalid_request";
    public static final String UNAUTHORIZED = "unauthorized";
    public static final String INELIGIBLE_EMAIL = "ineligible_email";
    public static final String NOT_FOUND = "not_found";
    public static final String PAYLOAD_TOO_LARGE = "payload_too_large";
    public static final String UNSUPPORTED_MEDIA_TYPE = "unsupported_media_type";
    public static final String METHOD_NOT_ALLOWED = "method_not_allowed";
    public static final String UPSTREAM_UNAVAILABLE = "upstream_unavailable";
    public static final String UPSTREAM_ERROR = "upstream_error";
    public static final String INTERNAL_ERROR = "internal_error";

    private ApiErrorCode() {
    }

    public static String forStatus(int status) {
        return switch (status) {
            case 400, 422 -> INVALID_REQUEST;
            case 401 -> UNAUTHORIZED;
            case 403 -> INELIGIBLE_EMAIL;
            case 404 -> NOT_FOUND;
            case 405 -> METHOD_NOT_ALLOWED;
            case 413 -> PAYLOAD_TOO_LARGE;
            case 415 -> UNSUPPORTED_MEDIA_TYPE;
            case 502 -> UPSTREAM_ERROR;
            case 503, 504 -> UPSTREAM_UNAVAILABLE;
            default -> status >= 500 ? INTERNAL_ERROR : INVALID_REQUEST;
        };
    }
}
