package org.puma.sdk.model;

import java.util.List;

/** Answer of {@code POST /api/v1/experiments/{id}/select}. */
public record Selection(String selectionId, String strategy, String manifestVersion, String model) {
}
