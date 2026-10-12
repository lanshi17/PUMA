package org.puma.sdk.model;

import java.util.List;

/** Answer of {@code GET /api/v1/datasets/records}. */
public record RecordPage(List<DataRecord> records, Integer total, Integer limit, Integer offset) {

    public List<DataRecord> recordsOrEmpty() {
        return records == null ? List.of() : List.copyOf(records);
    }

    public int totalCount() {
        return total == null ? 0 : total;
    }
}
