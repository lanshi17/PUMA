package org.puma.auth;

import java.util.ArrayDeque;
import java.util.Deque;
import java.util.List;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * Development/test delivery: keeps the last few messages in memory instead of sending them.
 *
 * <p>Deliberately simple and deliberately bounded (a sink that grows forever is a leak). Production
 * deployments must use {@code delivery=smtp}; this one is selected by default only so that a fresh
 * checkout can exercise the ownership flow without a mail server.
 */
public class SinkMailSender implements MailSender {
    private static final Logger LOG = LoggerFactory.getLogger(SinkMailSender.class);
    private static final int CAPACITY = 100;

    private final Deque<String[]> messages = new ArrayDeque<>();
    private final boolean logCode;

    public SinkMailSender() {
        this(false);
    }

    /**
     * @param logCode when {@code true} the plaintext code is written to the application log. Off by
     *     default: S25 requires the code to stay out of responses <em>and logs</em>, and the sink is
     *     the default delivery, so logging it by default would leak codes to anyone who can read the
     *     log. The in-memory {@link #lastCodeFor(String)} is unaffected - tests read codes from
     *     there, never from the log.
     */
    public SinkMailSender(boolean logCode) {
        this.logCode = logCode;
    }

    @Override
    public synchronized void sendCode(String email, String code) {
        if (messages.size() >= CAPACITY) {
            messages.removeFirst();
        }
        messages.addLast(new String[] {email, code});
        if (logCode) {
            LOG.info("mailbox-ownership code for {} (delivery=sink, dev only, sink-log-code=true): {}",
                    email, code);
        } else {
            LOG.debug("mailbox-ownership code for {} (delivery=sink; plaintext stays out of the log)",
                    email);
        }
    }

    /** Most recent messages, oldest first: {@code [email, code]} pairs. */
    public synchronized List<String[]> messages() {
        return List.copyOf(messages);
    }

    public synchronized String lastCodeFor(String email) {
        for (java.util.Iterator<String[]> iterator = messages.descendingIterator(); iterator.hasNext(); ) {
            String[] message = iterator.next();
            if (message[0].equals(email)) {
                return message[1];
            }
        }
        return null;
    }

    public synchronized void clear() {
        messages.clear();
    }
}
