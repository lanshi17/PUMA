package org.puma.api;

public final class ApiException extends RuntimeException {
    private final int status;
    private final String code;

    public ApiException(int status, String detail) {
        this(status, ApiErrorCode.forStatus(status), detail);
    }

    public ApiException(int status, String code, String detail) {
        super(detail);
        this.status = status;
        this.code = code;
    }

    public int status() {
        return status;
    }

    public String code() {
        return code;
    }
}
