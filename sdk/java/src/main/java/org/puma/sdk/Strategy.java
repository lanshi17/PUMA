package org.puma.sdk;

import com.fasterxml.jackson.annotation.JsonCreator;
import com.fasterxml.jackson.annotation.JsonValue;

/** Answering strategies accepted by the backend. */
public enum Strategy {
    DIRECT_VQA("direct_vqa"),
    RAG_VQA("rag_vqa"),
    STAGED_AGENT("staged_agent"),
    TOOL_VQA("tool_vqa");

    private final String wire;

    Strategy(String wire) {
        this.wire = wire;
    }

    @JsonValue
    public String wire() {
        return wire;
    }

    @JsonCreator
    public static Strategy fromWire(String value) {
        for (Strategy strategy : values()) {
            if (strategy.wire.equals(value)) {
                return strategy;
            }
        }
        throw new IllegalArgumentException("Unknown strategy: " + value);
    }
}
