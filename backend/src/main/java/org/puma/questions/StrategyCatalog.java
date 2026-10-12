package org.puma.questions;

import java.util.List;
import java.util.Set;

/** The strategies a client may request. Served by {@code GET /api/v1/strategies}. */
public final class StrategyCatalog {
    public record Strategy(String id, String name, String name_zh, String description,
            boolean requires_measurement_weights) {
    }

    public static final List<Strategy> ALL = List.of(
            new Strategy("direct_vqa", "Direct VQA", "直接视觉问答",
                    "Answer from the image and question alone; the baseline.", false),
            new Strategy("rag_vqa", "RAG VQA", "检索增强问答",
                    "Retrieve training-split obstetric text, then answer the image question.", false),
            new Strategy("staged_agent", "Staged agent", "多阶段 Agent",
                    "Observe, retrieve, answer, then re-check the evidence once.", false),
            new Strategy("tool_vqa", "Measurement-tool VQA", "CV 测量工具问答",
                    "Call the deterministic head-circumference measurement tool before answering;"
                            + " requires trained segmentation weights.", true));

    public static final Set<String> IDS = ALL.stream().map(Strategy::id).collect(java.util.stream.Collectors.toUnmodifiableSet());

    private StrategyCatalog() {
    }
}
