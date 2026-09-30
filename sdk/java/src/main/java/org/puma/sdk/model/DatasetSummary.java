package org.puma.sdk.model;

import java.util.List;

/** Answer of {@code GET /api/v1/datasets}. Missing prepared data yields truthful zero counts. */
public record DatasetSummary(List<Source> sources, Summary summary, String manifestVersion,
        List<String> warnings) {

    public record Source(String id, String name, String modality, String role, String url, String license,
            String status, String notes, Long downloadedBytes) {
    }

    public record Summary(Integer total, Integer train, Integer validation, Integer test, Integer groups,
            java.util.Map<String, Integer> byDomain) {
    }

    public Summary summaryOrZero() {
        return summary == null ? new Summary(0, 0, 0, 0, 0, java.util.Map.of()) : summary;
    }

    public List<String> warningsOrEmpty() {
        return warnings == null ? List.of() : List.copyOf(warnings);
    }
}
