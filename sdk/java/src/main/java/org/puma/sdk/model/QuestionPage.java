package org.puma.sdk.model;

import java.util.List;

/** Answer of {@code GET /api/v1/questions}: one page of the caller's own history. */
public record QuestionPage(List<Answer> items, Integer total, Integer limit, Integer offset) {

    public List<Answer> itemsOrEmpty() {
        return items == null ? List.of() : List.copyOf(items);
    }

    public int totalCount() {
        return total == null ? 0 : total;
    }
}
