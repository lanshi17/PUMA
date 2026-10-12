package org.puma.sdk.model;

/** Body of {@code POST /api/v1/experiments/{id}/select}. */
public record SelectionRequest(org.puma.sdk.Strategy strategy) {
}
