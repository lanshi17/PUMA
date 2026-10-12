package org.puma.sdk;

import com.fasterxml.jackson.annotation.JsonCreator;
import com.fasterxml.jackson.annotation.JsonValue;

/** Data splits accepted by {@code GET /api/v1/datasets/records}. */
public enum Split {
    TRAIN("train"),
    VALIDATION("validation"),
    TEST("test"),
    OFFICIAL_TEST_UNLABELED("official_test_unlabeled"),
    QUARANTINE("quarantine");

    private final String wire;

    Split(String wire) {
        this.wire = wire;
    }

    @JsonValue
    public String wire() {
        return wire;
    }

    @JsonCreator
    public static Split fromWire(String value) {
        for (Split split : values()) {
            if (split.wire.equals(value)) {
                return split;
            }
        }
        throw new IllegalArgumentException("Unknown split: " + value);
    }
}
