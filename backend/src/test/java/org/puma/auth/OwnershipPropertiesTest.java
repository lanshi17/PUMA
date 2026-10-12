package org.puma.auth;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import org.junit.jupiter.api.Test;

/**
 * 第 6 轮 R6E 保留项：{@code mode} 是闭集，拼错/留空必须**响亮失败**而不是静默退回 {@code off}。
 *
 * <p>R6E 的实测后果（fail-open）：`MODE=cod` 或 `MODE=` 时，用**别人的**邮箱不带码调用
 * `POST /api/v1/auth/token` 会拿到 200 + JWT，`GET /api/v1/auth/me` 也认那个邮箱，启动日志
 * 一条告警都没有 —— 想开归属校验的部署会静默跳过这道闸。所以这里钉住"合法值放行、非法值拒启"。
 */
class OwnershipPropertiesTest {

    @Test
    void theTwoDocumentedValuesAreAcceptedInAnyCasingOrPadding() {
        for (String value : new String[] {"off", "OFF", "off ", " code", "CODE", "Code\t"}) {
            OwnershipProperties properties = properties(value);
            properties.rejectUnknownMode();
            assertThat(properties.codeRequired()).isEqualTo("code".equalsIgnoreCase(value.trim()));
        }
    }

    @Test
    void aTypoIsRefusedAtStartupInsteadOfSilentlyDisablingTheGate() {
        OwnershipProperties properties = properties("cod");

        assertThatThrownBy(properties::rejectUnknownMode)
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("must be 'off' or 'code'")
                .hasMessageContaining("'cod'");
    }

    @Test
    void anEmptyValueIsRefusedTooAndTheMessageSaysToUnsetIt() {
        OwnershipProperties properties = properties("");

        assertThatThrownBy(properties::rejectUnknownMode)
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("empty value")
                .hasMessageContaining("unset it to use the default");
    }

    @Test
    void theDefaultValueIsOffAndPassesValidation() {
        OwnershipProperties properties = new OwnershipProperties();

        properties.rejectUnknownMode();

        assertThat(properties.getMode()).isEqualTo("off");
        assertThat(properties.codeRequired()).isFalse();
    }

    private static OwnershipProperties properties(String mode) {
        OwnershipProperties properties = new OwnershipProperties();
        properties.setMode(mode);
        return properties;
    }
}
