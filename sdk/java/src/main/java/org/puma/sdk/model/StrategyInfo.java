package org.puma.sdk.model;

import org.puma.sdk.Strategy;

/** One entry of {@code GET /api/v1/strategies}. */
public record StrategyInfo(String id, String name, String nameZh, String description,
        Boolean requiresMeasurementWeights) {

    /** Parsed strategy, or {@code null} when the backend publishes one this SDK does not know yet. */
    public Strategy strategy() {
        try {
            return Strategy.fromWire(id);
        } catch (IllegalArgumentException exception) {
            return null;
        }
    }

    public boolean needsMeasurementWeights() {
        return Boolean.TRUE.equals(requiresMeasurementWeights);
    }
}
