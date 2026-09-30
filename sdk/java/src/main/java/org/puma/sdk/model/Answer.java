package org.puma.sdk.model;

import java.time.Instant;
import java.time.format.DateTimeParseException;
import java.util.List;
import java.util.Map;

/**
 * One stored answer of {@code POST /api/v1/questions}, as returned by the ask, read and history
 * endpoints. {@code strategy} stays a raw wire string so a newer backend that adds a strategy does
 * not break older clients.
 */
public record Answer(String id, String question, String imageName, String createdAt, String answer,
        Boolean abstained, List<String> limitations, List<Evidence> evidence, List<Stage> stages,
        Metrics metrics, String strategy, String model, Map<String, Object> measurementToolObservation) {

    public record Evidence(String id, String source, String text, Double score) {
    }

    public record Stage(String name, String status, String summary, Double latencyMs) {
    }

    public record Metrics(Double latencyMs, Integer promptTokens, Integer completionTokens,
            Integer totalTokens, Integer calls, Boolean usageComplete) {
    }

    /** True when the model declined to answer instead of guessing. */
    public boolean didAbstain() {
        return Boolean.TRUE.equals(abstained);
    }

    public Instant createdAtInstant() {
        try {
            return createdAt == null ? null : Instant.parse(createdAt);
        } catch (DateTimeParseException exception) {
            return null;
        }
    }

    public List<String> limitationsOrEmpty() {
        return limitations == null ? List.of() : List.copyOf(limitations);
    }

    public List<Evidence> evidenceOrEmpty() {
        return evidence == null ? List.of() : List.copyOf(evidence);
    }

    public List<Stage> stagesOrEmpty() {
        return stages == null ? List.of() : List.copyOf(stages);
    }
}
