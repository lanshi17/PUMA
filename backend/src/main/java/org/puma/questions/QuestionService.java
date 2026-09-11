package org.puma.questions;

import java.io.IOException;
import java.time.Instant;
import java.util.Base64;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import org.puma.api.ApiException;
import org.puma.pipeline.PipelineClient;
import org.springframework.stereotype.Service;
import org.springframework.web.multipart.MultipartFile;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;
import tools.jackson.databind.node.ObjectNode;

@Service
public class QuestionService {
    public static final Set<String> STRATEGIES = Set.of("direct_vqa", "rag_vqa", "staged_agent", "tool_vqa");
    private static final long MAX_IMAGE_BYTES = 10L * 1024 * 1024;
    private final PipelineClient pipeline;
    private final QuestionRepository repository;
    private final ObjectMapper mapper;

    public QuestionService(PipelineClient pipeline, QuestionRepository repository, ObjectMapper mapper) {
        this.pipeline = pipeline;
        this.repository = repository;
        this.mapper = mapper;
    }

    public ObjectNode ask(MultipartFile image, String question, String strategy) {
        if (question == null || question.isBlank() || question.length() > 2000) {
            throw new ApiException(400, "Question must contain 1 to 2000 characters");
        }
        if (!STRATEGIES.contains(strategy)) {
            throw new ApiException(400, "Unknown strategy");
        }
        if (image.isEmpty()) {
            throw new ApiException(400, "Image is required");
        }
        if (image.getSize() > MAX_IMAGE_BYTES) {
            throw new ApiException(413, "Image must be at most 10 MiB");
        }
        String mime = image.getContentType();
        if (mime == null || !PipelineClient.isImage(mime)) {
            throw new ApiException(415, "Image must be PNG, JPEG, or WebP");
        }
        byte[] bytes;
        try {
            bytes = image.getBytes();
        } catch (IOException exception) {
            throw new ApiException(400, "Image could not be read");
        }
        if (!matchesSignature(bytes, mime)) {
            throw new ApiException(415, "Image contents do not match its declared type");
        }
        JsonNode upstream = pipeline.post("/v1/answer", Map.of(
                "question", question.strip(), "strategy", strategy,
                "image_base64", Base64.getEncoder().encodeToString(bytes), "image_mime", mime));
        if (!(upstream instanceof ObjectNode response) || !response.path("answer").isTextual()
                || !response.path("abstained").isBoolean() || !response.path("limitations").isArray()
                || !response.path("evidence").isArray() || !response.path("stages").isArray()
                || !response.path("metrics").isObject() || !response.path("strategy").isTextual()
                || !response.path("model").isTextual()) {
            throw new ApiException(502, "Pipeline returned an invalid answer response");
        }
        String id = UUID.randomUUID().toString();
        Instant now = Instant.now();
        response.put("id", id);
        response.put("question", question.strip());
        response.put("image_name", imageName(image.getOriginalFilename()));
        response.put("created_at", now.toString());
        repository.save(new QuestionRecord(id, now, mapper.writeValueAsString(response)));
        return response;
    }

    public List<JsonNode> history() {
        return repository.findTop50ByOrderByCreatedAtDesc().stream()
                .map(record -> mapper.readTree(record.getResponseJson())).toList();
    }

    private static String imageName(String original) {
        if (original == null || original.isBlank()) {
            return "image";
        }
        String name = original.replace('\\', '/');
        name = name.substring(name.lastIndexOf('/') + 1).replaceAll("[\\p{Cntrl}]", "");
        return name.isBlank() ? "image" : name.substring(0, Math.min(name.length(), 255));
    }

    private static boolean matchesSignature(byte[] bytes, String mime) {
        return switch (mime) {
            case "image/png" -> bytes.length >= 8 && bytes[0] == (byte) 0x89 && bytes[1] == 'P'
                    && bytes[2] == 'N' && bytes[3] == 'G' && bytes[4] == 13 && bytes[5] == 10
                    && bytes[6] == 26 && bytes[7] == 10;
            case "image/jpeg" -> bytes.length >= 3 && bytes[0] == (byte) 0xff
                    && bytes[1] == (byte) 0xd8 && bytes[2] == (byte) 0xff;
            case "image/webp" -> bytes.length >= 12 && bytes[0] == 'R' && bytes[1] == 'I'
                    && bytes[2] == 'F' && bytes[3] == 'F' && bytes[8] == 'W' && bytes[9] == 'E'
                    && bytes[10] == 'B' && bytes[11] == 'P';
            default -> false;
        };
    }
}
