package org.puma.sdk.model;

import com.fasterxml.jackson.annotation.JsonProperty;
import java.util.List;
import java.util.Map;

/**
 * One evaluation run. Text metrics are word-surface signals, not clinical correctness; censored
 * transient failures are reported separately and never folded into the scored means.
 */
public record Experiment(String id, String status, String split, String createdAt, List<String> strategies,
        Integer limit, Progress progress, List<Result> results, List<Comparison> comparisons, String error,
        String recommendation, String recommendationBasis, String manifestVersion, String model) {

    public record Progress(Integer completed, Integer total) {
    }

    public record Result(String strategy, Integer n, Integer groups, Double exactMatch, Double tokenF1,
            Double containsMatch, Double referenceCoverage, Double coverage, Double meanLatencyMs,
            Integer totalTokens, Integer calls, Integer errors, Integer transportErrors, Boolean usageComplete,
            List<Double> tokenF1Ci95, Map<String, Object> byAnnotationType, Integer numericN,
            @JsonProperty("numeric_within_2mm") Double numericWithin2mm, Double numericMaeMm) {
    }

    public record Comparison(String strategy, String baseline, Double tokenF1Delta,
            List<Double> pairedGroupCi95) {
    }

    public boolean isTerminal() {
        return "completed".equals(status) || "failed".equals(status) || "interrupted".equals(status);
    }

    public boolean isFailed() {
        return "failed".equals(status) || "interrupted".equals(status);
    }

    public List<Result> resultsOrEmpty() {
        return results == null ? List.of() : List.copyOf(results);
    }

    public Result result(String strategy) {
        return resultsOrEmpty().stream()
                .filter(result -> result.strategy().equals(strategy))
                .findFirst()
                .orElse(null);
    }
}
