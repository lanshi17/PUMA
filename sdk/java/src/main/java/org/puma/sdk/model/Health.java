package org.puma.sdk.model;

import java.util.List;

/** Answer of {@code GET /api/v1/health}. Always HTTP 200; {@code degraded} means the pipeline is down. */
public record Health(String status, String service, Pipeline pipeline) {
    public record Pipeline(String status, Boolean providerConfigured, String model, List<String> strategies) {
    }

    public boolean isDegraded() {
        return !"ok".equals(status);
    }

    /** True when a multimodal provider is configured, i.e. questions can actually be answered. */
    public boolean providerConfigured() {
        return pipeline != null && Boolean.TRUE.equals(pipeline.providerConfigured());
    }
}
