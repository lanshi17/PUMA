package org.puma.sdk.model;

import java.util.Map;

/**
 * One normalised question record. {@code imagePath} is relative metadata: the API never accepts a
 * path, only a record id, so fetch bytes through {@code PumaClient#datasetImage}.
 *
 * <p>{@code modality}, {@code officialSplit}, {@code annotationType} and {@code provenance} describe
 * where the record came from; {@code provenance} is source-specific and passed through verbatim.
 */
public record DataRecord(String id, String source, String question, String answer, String domain,
        String split, String groupId, String imagePath, String annotationType, String modality,
        String officialSplit, Map<String, Object> provenance) {

    public Map<String, Object> provenanceOrEmpty() {
        return provenance == null ? Map.of() : Map.copyOf(provenance);
    }
}
