package org.puma.sdk.model;

import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.annotation.JsonProperty;
import java.util.List;
import java.util.Map;
import org.puma.sdk.Strategy;

/** Body of {@code POST /api/v1/experiments}. */
@JsonInclude(JsonInclude.Include.NON_NULL)
public record ExperimentRequest(String split, List<Strategy> strategies, Integer limit,
        @JsonProperty("selection_id") String selectionId) {

    /** A validation comparison over one or more strategies. */
    public static ExperimentRequest validation(List<Strategy> strategies, int limit) {
        return new ExperimentRequest("validation", List.copyOf(strategies), limit, null);
    }

    /** A final test run, which only the locked validation selection may execute. */
    public static ExperimentRequest test(String selectionId, Strategy strategy, int limit) {
        return new ExperimentRequest("test", List.of(strategy), limit, selectionId);
    }
}
