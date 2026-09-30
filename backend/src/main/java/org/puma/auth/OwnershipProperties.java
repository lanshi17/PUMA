package org.puma.auth;

import jakarta.annotation.PostConstruct;
import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * Mailbox-ownership settings (SPEC D). Defaults keep the previous behaviour: {@code mode=off} means
 * a caller is trusted as soon as it names an eligible mailbox, which is what an intranet deployment
 * behind another authenticating proxy wants and what every existing test and client expects.
 *
 * <p>{@code mode=code} makes the caller prove it controls the mailbox by returning a one-time code
 * that was delivered to it.
 */
@ConfigurationProperties(prefix = "puma.auth.ownership")
public class OwnershipProperties {
    /** {@code off} (default, trust the mailbox name) or {@code code} (prove it with a mailed code). */
    private String mode = "off";
    /** How the code reaches the mailbox: {@code sink} (dev/test: bounded in-memory record) or {@code smtp}. */
    private String delivery = "sink";
    private int codeTtlMinutes = 5;
    private int maxAttempts = 5;
    private int maxChallengesPerWindow = 3;
    private int windowMinutes = 15;
    private String smtpHost = "";
    private int smtpPort = 25;
    private String smtpUsername = "";
    private String smtpPassword = "";
    private String smtpFrom = "puma@localhost";
    private boolean smtpStartTls = false;
    private String smtpTrustStore = "";
    private String smtpTrustStorePassword = "";
    private boolean sinkLogCode = false;
    private int timeoutSeconds = 10;

    public boolean codeRequired() {
        return "code".equalsIgnoreCase(mode == null ? "" : mode.trim());
    }

    /**
     * {@code mode} 是**闭集**（`off` / `code`），所以不认识的值在这里就拒掉，而不是回落成 {@code off}。
     *
     * <p>为什么这次是 fail-fast 而不是像 {@code delivery} 那样只打 WARN：两者误配的后果不对称。
     * {@code delivery} 写错是 **fail-closed**（码根本发不出去，没人能登录）；{@code mode} 写错是
     * **fail-open** —— 第 6 轮 R6E 实测 `MODE=cod`（或留空）等价于 `off`：用一个**别人的**邮箱
     * `POST /auth/token`（不带码）就拿到 200 + JWT，`GET /auth/me` 也认那个不属于调用者的邮箱，
     * 而整份启动日志**一条告警都没有**。也就是说，一个想开启归属校验却把值拼错的部署，会静默退回
     * "知道学号邮箱就能拿令牌"的老流程 —— 这类"安全闸被跳过且无人知晓"的误配必须响亮失败。
     */
    @PostConstruct
    void rejectUnknownMode() {
        String value = mode == null ? "" : mode.trim();
        if (!"off".equalsIgnoreCase(value) && !"code".equalsIgnoreCase(value)) {
            throw new IllegalStateException("puma.auth.ownership.mode must be 'off' or 'code' (got "
                    + (value.isEmpty() ? "an empty value; unset it to use the default" : "'" + value + "'")
                    + "). Any other value used to fall back to 'off', which silently skips mailbox "
                    + "ownership verification - so it is refused at startup instead.");
        }
    }

    public String getMode() {
        return mode;
    }

    public void setMode(String mode) {
        this.mode = mode;
    }

    public String getDelivery() {
        return delivery;
    }

    public void setDelivery(String delivery) {
        this.delivery = delivery;
    }

    public int getCodeTtlMinutes() {
        return codeTtlMinutes;
    }

    public void setCodeTtlMinutes(int codeTtlMinutes) {
        this.codeTtlMinutes = codeTtlMinutes;
    }

    public int getMaxAttempts() {
        return maxAttempts;
    }

    public void setMaxAttempts(int maxAttempts) {
        this.maxAttempts = maxAttempts;
    }

    public int getMaxChallengesPerWindow() {
        return maxChallengesPerWindow;
    }

    public void setMaxChallengesPerWindow(int maxChallengesPerWindow) {
        this.maxChallengesPerWindow = maxChallengesPerWindow;
    }

    public int getWindowMinutes() {
        return windowMinutes;
    }

    public void setWindowMinutes(int windowMinutes) {
        this.windowMinutes = windowMinutes;
    }

    public String getSmtpHost() {
        return smtpHost;
    }

    public void setSmtpHost(String smtpHost) {
        this.smtpHost = smtpHost;
    }

    public int getSmtpPort() {
        return smtpPort;
    }

    public void setSmtpPort(int smtpPort) {
        this.smtpPort = smtpPort;
    }

    public String getSmtpUsername() {
        return smtpUsername;
    }

    public void setSmtpUsername(String smtpUsername) {
        this.smtpUsername = smtpUsername;
    }

    public String getSmtpPassword() {
        return smtpPassword;
    }

    public void setSmtpPassword(String smtpPassword) {
        this.smtpPassword = smtpPassword;
    }

    public String getSmtpFrom() {
        return smtpFrom;
    }

    public void setSmtpFrom(String smtpFrom) {
        this.smtpFrom = smtpFrom;
    }

    public boolean isSmtpStartTls() {
        return smtpStartTls;
    }

    public void setSmtpStartTls(boolean smtpStartTls) {
        this.smtpStartTls = smtpStartTls;
    }

    public String getSmtpTrustStore() {
        return smtpTrustStore;
    }

    public void setSmtpTrustStore(String smtpTrustStore) {
        this.smtpTrustStore = smtpTrustStore;
    }

    public String getSmtpTrustStorePassword() {
        return smtpTrustStorePassword;
    }

    public void setSmtpTrustStorePassword(String smtpTrustStorePassword) {
        this.smtpTrustStorePassword = smtpTrustStorePassword;
    }

    /**
     * Whether the development sink writes the plaintext code to the application log.
     *
     * <p>Off by default: S25 says the code must not appear in responses <em>or logs</em>, and the sink
     * is the default delivery, so a fresh checkout with {@code mode=code} would otherwise leak codes
     * to anyone who can read the log. Turn it on only for local debugging - tests read codes from
     * {@link SinkMailSender#lastCodeFor(String)} instead of the log.
     */
    public boolean isSinkLogCode() {
        return sinkLogCode;
    }

    public void setSinkLogCode(boolean sinkLogCode) {
        this.sinkLogCode = sinkLogCode;
    }

    public int getTimeoutSeconds() {
        return timeoutSeconds;
    }

    public void setTimeoutSeconds(int timeoutSeconds) {
        this.timeoutSeconds = timeoutSeconds;
    }
}
