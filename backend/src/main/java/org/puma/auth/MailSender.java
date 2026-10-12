package org.puma.auth;

/**
 * Delivers a mailbox-ownership code (SPEC D).
 *
 * <p>Two implementations exist: {@link SinkMailSender} (dev/test, bounded in-memory record) and
 * {@link SmtpMailSender} (hand-written minimal SMTP over the JDK, because the project's "no new
 * dependency" rule forbids {@code spring-boot-starter-mail}).
 *
 * <p>Delivery problems must surface as a thrown {@link org.puma.api.ApiException} so the caller can
 * fail the whole challenge: a code that was never delivered must not stay usable (SPEC F19).
 */
public interface MailSender {
    /**
     * @param email normalized, eligible mailbox (already free of CR/LF - see {@link EmailPolicy})
     * @param code  the plaintext one-time code
     * @throws org.puma.api.ApiException when delivery fails
     */
    void sendCode(String email, String code);
}
