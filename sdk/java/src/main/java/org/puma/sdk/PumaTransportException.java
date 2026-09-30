package org.puma.sdk;

/** The backend could not be reached, or its answer could not be read as JSON. */
public class PumaTransportException extends RuntimeException {
    public PumaTransportException(String message, Throwable cause) {
        super(message, cause);
    }

    public PumaTransportException(String message) {
        super(message);
    }
}
