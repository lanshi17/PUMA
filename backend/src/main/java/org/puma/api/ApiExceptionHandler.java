package org.puma.api;

import java.util.LinkedHashMap;
import java.util.Map;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.web.HttpMediaTypeNotSupportedException;
import org.springframework.web.HttpRequestMethodNotSupportedException;
import org.springframework.web.bind.MissingServletRequestParameterException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.method.annotation.HandlerMethodValidationException;
import org.springframework.web.multipart.MaxUploadSizeExceededException;
import org.springframework.web.multipart.MultipartException;
import org.springframework.web.multipart.support.MissingServletRequestPartException;
import org.springframework.web.servlet.resource.NoResourceFoundException;

/**
 * Every failure leaves this service as {@code {"detail", "code", "status"}} with a stable code, so
 * SDKs never have to parse prose.
 */
@RestControllerAdvice
public class ApiExceptionHandler {
    private static final Logger log = LoggerFactory.getLogger(ApiExceptionHandler.class);

    @ExceptionHandler(ApiException.class)
    ResponseEntity<Map<String, Object>> handleApi(ApiException exception) {
        return error(exception.status(), exception.code(), exception.getMessage());
    }

    @ExceptionHandler(MaxUploadSizeExceededException.class)
    ResponseEntity<Map<String, Object>> handleSize(MaxUploadSizeExceededException exception) {
        return error(413, ApiErrorCode.PAYLOAD_TOO_LARGE,
                "Image must be at most 10 MiB; total upload must be at most 11 MiB");
    }

    @ExceptionHandler({MissingServletRequestParameterException.class, MissingServletRequestPartException.class,
            HttpMessageNotReadableException.class, HandlerMethodValidationException.class, MultipartException.class,
            org.springframework.web.method.annotation.MethodArgumentTypeMismatchException.class})
    ResponseEntity<Map<String, Object>> handleBadRequest(Exception exception) {
        return error(400, ApiErrorCode.INVALID_REQUEST, "Invalid request: check the required fields and parameter types");
    }

    @ExceptionHandler(HttpMediaTypeNotSupportedException.class)
    ResponseEntity<Map<String, Object>> handleMediaType(HttpMediaTypeNotSupportedException exception) {
        return error(415, ApiErrorCode.UNSUPPORTED_MEDIA_TYPE, "Unsupported request content type");
    }

    @ExceptionHandler(HttpRequestMethodNotSupportedException.class)
    ResponseEntity<Map<String, Object>> handleMethod(HttpRequestMethodNotSupportedException exception) {
        return error(405, ApiErrorCode.METHOD_NOT_ALLOWED, "Method not allowed for this resource");
    }

    @ExceptionHandler(NoResourceFoundException.class)
    ResponseEntity<Map<String, Object>> handleNotFound(NoResourceFoundException exception) {
        return error(404, ApiErrorCode.NOT_FOUND, "Resource not found");
    }

    @ExceptionHandler(Exception.class)
    ResponseEntity<Map<String, Object>> handleUnexpected(Exception exception) {
        // Do not log request bodies, image data, provider responses, or secrets.
        log.error("Request failed with {}", exception.getClass().getSimpleName());
        return error(500, ApiErrorCode.INTERNAL_ERROR, "Internal service error");
    }

    static ResponseEntity<Map<String, Object>> error(int status, String code, String detail) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("detail", detail);
        body.put("code", code);
        body.put("status", status);
        return ResponseEntity.status(status).body(body);
    }
}
