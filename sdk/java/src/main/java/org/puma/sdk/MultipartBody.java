package org.puma.sdk;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Map;

/** Builds a {@code multipart/form-data} body; the JDK HttpClient has no multipart support. */
final class MultipartBody {
    private final byte[] bytes;
    private final String contentType;

    private MultipartBody(byte[] bytes, String contentType) {
        this.bytes = bytes;
        this.contentType = contentType;
    }

    byte[] bytes() {
        return bytes;
    }

    String contentType() {
        return contentType;
    }

    static MultipartBody of(String boundary, Map<String, String> fields, String fileField, String filename,
            String mime, byte[] file) {
        try {
            ByteArrayOutputStream out = new ByteArrayOutputStream(file.length + 1024);
            for (Map.Entry<String, String> field : fields.entrySet()) {
                write(out, "--" + boundary + "\r\n");
                write(out, "Content-Disposition: form-data; name=\"" + escape(field.getKey()) + "\"\r\n\r\n");
                write(out, field.getValue() == null ? "" : field.getValue());
                write(out, "\r\n");
            }
            write(out, "--" + boundary + "\r\n");
            write(out, "Content-Disposition: form-data; name=\"" + escape(fileField) + "\"; filename=\""
                    + escape(filename) + "\"\r\n");
            write(out, "Content-Type: " + mime + "\r\n\r\n");
            out.write(file);
            write(out, "\r\n--" + boundary + "--\r\n");
            return new MultipartBody(out.toByteArray(), "multipart/form-data; boundary=" + boundary);
        } catch (IOException exception) {
            // Writing into a byte array cannot fail; keep the checked exception out of the API.
            throw new IllegalStateException("Unable to build multipart body", exception);
        }
    }

    private static void write(ByteArrayOutputStream out, String text) throws IOException {
        out.write(text.getBytes(StandardCharsets.UTF_8));
    }

    /** Header values must not be able to inject extra parts or headers. */
    private static String escape(String value) {
        return value == null ? "" : value.replaceAll("[\\r\\n\"\\\\]", "_");
    }
}
