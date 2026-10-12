package org.puma.auth;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.GeneralSecurityException;
import java.security.KeyStore;
import java.util.ArrayList;
import java.util.Base64;
import java.util.List;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLParameters;
import javax.net.ssl.SSLSocket;
import javax.net.ssl.SSLSocketFactory;
import javax.net.ssl.TrustManagerFactory;
import org.puma.api.ApiErrorCode;
import org.puma.api.ApiException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * Minimal SMTP client written against the JDK (SPEC D / F21).
 *
 * <p>Why hand-written: the project forbids new dependencies, so {@code spring-boot-starter-mail} is
 * not available. The subset implemented here is deliberately small - {@code EHLO}, optional
 * {@code STARTTLS}, optional {@code AUTH LOGIN}, {@code MAIL FROM}, {@code RCPT TO}, {@code DATA},
 * {@code QUIT} - and every step is verified against the expected reply code, because the failure mode
 * that matters is not "SMTP is hard" but "delivery failed and we issued a token anyway".
 *
 * <p>Hardening: connect/read timeouts, bounded reply lines and message size, CR/LF rejected in every
 * value that reaches the wire (header injection), dot-stuffing in the body, and every protocol
 * deviation turned into a 503 rather than a silent success. STARTTLS also performs hostname
 * verification (endpoint identification), so a trusted-but-wrong certificate is refused.
 */
public class SmtpMailSender implements MailSender {
    private static final Logger LOG = LoggerFactory.getLogger(SmtpMailSender.class);
    private static final int MAX_REPLY_LINES = 100;
    private static final int MAX_MESSAGE_BYTES = 16 * 1024;

    private final String host;
    private final int port;
    private final String from;
    private final String username;
    private final String password;
    private final boolean startTls;
    private final int timeoutMillis;
    private final String trustStorePath;
    private final String trustStorePassword;

    public SmtpMailSender(String host, int port, String from, String username, String password,
            boolean startTls, int timeoutSeconds) {
        this(host, port, from, username, password, startTls, timeoutSeconds, "", "");
    }

    /**
     * @param trustStorePath optional {@code PKCS12}/{@code JKS} trust store used instead of the JVM
     *     default one; lets a deployment pin the relay's private CA without touching the system trust
     *     store. Empty means "use the JDK default trust store".
     */
    public SmtpMailSender(String host, int port, String from, String username, String password,
            boolean startTls, int timeoutSeconds, String trustStorePath, String trustStorePassword) {
        this.host = host;
        this.port = port;
        this.from = from;
        this.username = username == null ? "" : username;
        this.password = password == null ? "" : password;
        this.startTls = startTls;
        this.timeoutMillis = Math.max(1, timeoutSeconds) * 1000;
        this.trustStorePath = trustStorePath == null ? "" : trustStorePath.trim();
        this.trustStorePassword = trustStorePassword == null ? "" : trustStorePassword;
    }

    @Override
    public void sendCode(String email, String code) {
        String subject = "Your PUMA access code";
        String body = "Your PUMA access code is " + safe(code) + ".\n\n"
                + "It expires shortly and can be used once. If you did not request it, ignore this message.\n";
        String message = "From: " + requireClean(from, "from") + "\r\n"
                + "To: " + requireClean(email, "recipient") + "\r\n"
                + "Subject: " + subject + "\r\n"
                + "MIME-Version: 1.0\r\n"
                + "Content-Type: text/plain; charset=utf-8\r\n"
                + "\r\n"
                + dotStuff(body);
        if (message.getBytes(StandardCharsets.UTF_8).length > MAX_MESSAGE_BYTES) {
            throw deliveryFailed("message too large", null);
        }
        try (Socket socket = new Socket()) {
            socket.connect(new InetSocketAddress(host, port), timeoutMillis);
            socket.setSoTimeout(timeoutMillis);
            BufferedReader in = new BufferedReader(
                    new InputStreamReader(socket.getInputStream(), StandardCharsets.UTF_8));
            BufferedWriter out = new BufferedWriter(
                    new OutputStreamWriter(socket.getOutputStream(), StandardCharsets.UTF_8));
            expect(in, "220");
            String hostname = "puma.local";
            send(out, "EHLO " + hostname);
            int ehlo = expect(in, "250");
            if (startTls) {
                send(out, "STARTTLS");
                expect(in, "220");
                socket.close();
                try (Socket tls = startTlsSocket()) {
                    in = new BufferedReader(new InputStreamReader(tls.getInputStream(), StandardCharsets.UTF_8));
                    out = new BufferedWriter(new OutputStreamWriter(tls.getOutputStream(), StandardCharsets.UTF_8));
                    send(out, "EHLO " + hostname);
                    expect(in, "250");
                    finishHandshake(in, out, email, message);
                }
                return;
            }
            finishHandshake(in, out, email, message);
        } catch (ApiException exception) {
            throw exception;
        } catch (IOException | RuntimeException exception) {
            throw deliveryFailed(exception.getMessage(), exception);
        }
    }

    /**
     * Opens the TLS leg of STARTTLS.
     *
     * <p>Endpoint identification is not optional here: without
     * {@link SSLParameters#setEndpointIdentificationAlgorithm(String)} the JDK only checks that the
     * certificate chains to a trusted CA, so any certificate from any trusted CA - for a completely
     * different hostname - would be accepted. An attacker with a network position and such a
     * certificate could impersonate the relay and harvest {@code smtp-username}/{@code smtp-password}
     * (AUTH LOGIN) and the access code itself (F21).
     */
    private Socket startTlsSocket() throws IOException {
        SSLSocketFactory factory = trustStorePath.isEmpty()
                ? (SSLSocketFactory) SSLSocketFactory.getDefault()
                : trustStoreContext().getSocketFactory();
        SSLSocket tls = (SSLSocket) factory.createSocket(host, port);
        SSLParameters parameters = tls.getSSLParameters();
        parameters.setEndpointIdentificationAlgorithm("HTTPS");
        tls.setSSLParameters(parameters);
        tls.setSoTimeout(timeoutMillis);
        tls.startHandshake();
        return tls;
    }

    private SSLContext trustStoreContext() throws IOException {
        try (InputStream in = Files.newInputStream(Path.of(trustStorePath))) {
            KeyStore store = KeyStore.getInstance(KeyStore.getDefaultType());
            store.load(in, trustStorePassword.toCharArray());
            TrustManagerFactory managers =
                    TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm());
            managers.init(store);
            SSLContext context = SSLContext.getInstance("TLS");
            context.init(null, managers.getTrustManagers(), null);
            return context;
        } catch (GeneralSecurityException | IOException failure) {
            throw deliveryFailed("the configured SMTP trust store is unusable", failure);
        }
    }

    private void finishHandshake(BufferedReader in, BufferedWriter out, String email, String message)
            throws IOException {
        if (!username.isEmpty()) {
            send(out, "AUTH LOGIN");
            expect(in, "334");
            send(out, Base64.getEncoder().encodeToString(username.getBytes(StandardCharsets.UTF_8)));
            expect(in, "334");
            send(out, Base64.getEncoder().encodeToString(password.getBytes(StandardCharsets.UTF_8)));
            expect(in, "235");
        }
        send(out, "MAIL FROM:<" + requireClean(from, "from") + ">");
        expect(in, "250");
        send(out, "RCPT TO:<" + requireClean(email, "recipient") + ">");
        int accepted = expect(in, "250", "251");
        send(out, "DATA");
        expect(in, "354");
        out.write(message);
        if (!message.endsWith("\r\n")) {
            out.write("\r\n");
        }
        out.write(".\r\n");
        out.flush();
        expect(in, "250");
        send(out, "QUIT");
        try {
            expect(in, "221");
        } catch (ApiException ignored) {
            // The message was accepted before QUIT; a grumpy goodbye is not a delivery failure.
            LOG.debug("SMTP server did not acknowledge QUIT");
        }
        LOG.debug("delivered ownership code to {} (rcpt reply {})", email, accepted);
    }

    private static void send(BufferedWriter out, String line) throws IOException {
        out.write(line);
        out.write("\r\n");
        out.flush();
    }

    /** Reads a reply and asserts its code is one of {@code expected}. Returns the code that matched. */
    private static int expect(BufferedReader in, String... expected) throws IOException {
        String code = readReply(in);
        for (String candidate : expected) {
            if (candidate.equals(code)) {
                return Integer.parseInt(code);
            }
        }
        throw new ApiException(503, ApiErrorCode.UPSTREAM_UNAVAILABLE,
                "mail delivery failed (SMTP reply " + code + ")");
    }

    /** Reads a (possibly multi-line) SMTP reply, returning its three-digit code. */
    private static String readReply(BufferedReader in) throws IOException {
        List<String> lines = new ArrayList<>();
        String code = null;
        for (int index = 0; index < MAX_REPLY_LINES; index++) {
            String line = in.readLine();
            if (line == null) {
                throw new IOException("connection closed while reading SMTP reply");
            }
            lines.add(line);
            if (line.length() < 3) {
                throw new IOException("malformed SMTP reply: " + line);
            }
            String current = line.substring(0, 3);
            if (!current.chars().allMatch(Character::isDigit)) {
                throw new IOException("malformed SMTP reply code: " + line);
            }
            if (code == null) {
                code = current;
            } else if (!code.equals(current)) {
                throw new IOException("inconsistent SMTP reply codes");
            }
            if (line.length() == 3 || line.charAt(3) != '-') {
                return code;
            }
        }
        throw new IOException("SMTP reply exceeded " + MAX_REPLY_LINES + " lines");
    }

    private static String safe(String value) {
        return value == null ? "" : value.replace("\r", "").replace("\n", "");
    }

    /** Rejects CR/LF before a value can reach the wire - header injection, not a formatting concern. */
    private static String requireClean(String value, String what) {
        String clean = safe(value).trim();
        if (clean.isEmpty() || clean.indexOf('\r') >= 0 || clean.indexOf('\n') >= 0
                || !clean.equals(value == null ? "" : value.trim())) {
            throw deliveryFailed("invalid " + what + " for mail delivery", null);
        }
        return clean;
    }

    private static String dotStuff(String body) {
        return body.replace("\n", "\r\n").replace("\r\r\n", "\r\n")
                .replaceAll("(?m)^\\.", "..");
    }

    private static ApiException deliveryFailed(String reason, Throwable cause) {
        LOG.warn("mail delivery failed: {}", reason);
        return new ApiException(503, ApiErrorCode.UPSTREAM_UNAVAILABLE,
                "mail delivery failed; no access code was sent");
    }
}
