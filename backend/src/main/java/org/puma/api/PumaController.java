package org.puma.api;

import java.util.List;
import java.util.Map;
import java.util.Set;
import org.puma.pipeline.PipelineClient;
import org.puma.questions.QuestionService;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RequestPart;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ObjectNode;

@RestController
@RequestMapping("/api")
public class PumaController {
    private static final Set<String> SPLITS = Set.of("train", "validation", "test", "official_test_unlabeled", "quarantine");
    private final PipelineClient pipeline;
    private final QuestionService questions;

    public PumaController(PipelineClient pipeline, QuestionService questions) {
        this.pipeline = pipeline;
        this.questions = questions;
    }

    @GetMapping("/health")
    public Map<String, Object> health() {
        try {
            JsonNode status = pipeline.get("/v1/health");
            return Map.of("status", "ok", "service", "puma-backend", "pipeline", Map.of(
                    "status", status.path("status").asString("unknown"),
                    "provider_configured", status.path("provider_configured").asBoolean(false),
                    "model", status.path("model").asString(""),
                    "strategies", status.path("strategies")));
        } catch (ApiException exception) {
            return Map.of("status", "degraded", "service", "puma-backend", "pipeline", Map.of(
                    "status", "unavailable", "provider_configured", false, "model", "", "strategies", List.of()));
        }
    }

    @PostMapping(value = "/questions", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ObjectNode ask(@RequestPart("image") MultipartFile image,
            @RequestParam("question") String question,
            @RequestParam(value = "strategy", defaultValue = "staged_agent") String strategy) {
        return questions.ask(image, question, strategy);
    }

    @GetMapping("/questions")
    public List<JsonNode> history() {
        return questions.history();
    }

    @GetMapping("/datasets")
    public JsonNode datasets() {
        return pipeline.get("/v1/datasets");
    }

    @GetMapping("/datasets/records")
    public JsonNode records(@RequestParam(value = "split", defaultValue = "validation") String split,
            @RequestParam(value = "limit", defaultValue = "20") int limit) {
        if (!SPLITS.contains(split) || limit < 1 || limit > 200) {
            throw new ApiException(400, "Split must be valid and limit must be between 1 and 200");
        }
        return pipeline.records(split, limit);
    }

    @GetMapping("/datasets/image")
    public ResponseEntity<byte[]> image(@RequestParam("record_id") String recordId) {
        if (recordId.isBlank() || recordId.length() > 200 || recordId.chars().anyMatch(Character::isISOControl)) {
            throw new ApiException(400, "A valid record_id of at most 200 characters is required");
        }
        return pipeline.image(recordId);
    }

    @GetMapping("/experiments")
    public JsonNode experiments() {
        return pipeline.get("/v1/experiments");
    }

    @PostMapping("/experiments")
    public ResponseEntity<JsonNode> createExperiment(@RequestBody JsonNode request) {
        String split = request.path("split").asString("");
        JsonNode strategies = request.path("strategies");
        JsonNode limit = request.path("limit");
        if (!request.isObject() || !("validation".equals(split) || "test".equals(split))
                || !strategies.isArray() || strategies.isEmpty() || strategies.size() > 3
                || !limit.isIntegralNumber() || !limit.canConvertToInt() || limit.asInt() < 1 || limit.asInt() > 200) {
            throw new ApiException(400, "Experiment requires validation/test split, 1 to 3 strategies, and an integer limit from 1 to 200");
        }
        Set<String> unique = new java.util.HashSet<>();
        for (JsonNode strategy : strategies) {
            if (!strategy.isTextual() || !QuestionService.STRATEGIES.contains(strategy.asString())
                    || !unique.add(strategy.asString())) {
                throw new ApiException(400, "Experiment strategies must be supported and unique");
            }
        }
        if ("test".equals(split) && (!request.path("selection_id").isTextual()
                || request.path("selection_id").asString().isBlank())) {
            throw new ApiException(422, "Test evaluation requires a locked validation selection_id");
        }
        if (request.has("selection_id")) {
            checkId(request.path("selection_id").asString(""));
        }
        return ResponseEntity.status(HttpStatus.ACCEPTED).body(pipeline.post("/v1/experiments", request));
    }

    @GetMapping("/experiments/{id}")
    public JsonNode experiment(@PathVariable("id") String id) {
        checkId(id);
        return pipeline.get("/v1/experiments/" + id);
    }

    @PostMapping("/experiments/{id}/select")
    public JsonNode select(@PathVariable("id") String id, @RequestBody JsonNode request) {
        checkId(id);
        if (!request.isObject() || !QuestionService.STRATEGIES.contains(request.path("strategy").asString(""))) {
            throw new ApiException(400, "Selection requires a supported strategy");
        }
        return pipeline.post("/v1/experiments/" + id + "/select", request);
    }

    private static void checkId(String id) {
        if (!id.matches("[A-Za-z0-9_-]{1,100}")) {
            throw new ApiException(400, "Invalid experiment or selection ID");
        }
    }
}
