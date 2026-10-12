package org.puma.api;

import jakarta.servlet.http.HttpServletRequest;
import java.net.URI;
import java.util.List;
import org.puma.auth.Caller;
import org.puma.questions.QuestionService;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RequestPart;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;
import tools.jackson.databind.JsonNode;

/** Image question answering. Records are private to the mailbox that created them. */
@RestController
@RequestMapping("/api/v1/questions")
public class QuestionController {
    private final QuestionService questions;

    public QuestionController(QuestionService questions) {
        this.questions = questions;
    }

    @PostMapping(consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ResponseEntity<JsonNode> ask(HttpServletRequest request,
            @RequestPart("image") MultipartFile image,
            @RequestParam("question") String question,
            @RequestParam(value = "strategy", defaultValue = "staged_agent") String strategy) {
        JsonNode answer = questions.ask(Caller.of(request), image, question, strategy);
        return ResponseEntity.created(URI.create("/api/v1/questions/" + answer.path("id").asString())).body(answer);
    }

    @GetMapping
    public QuestionService.HistoryPage history(HttpServletRequest request,
            @RequestParam(value = "limit", defaultValue = "20") int limit,
            @RequestParam(value = "offset", defaultValue = "0") int offset) {
        return questions.history(Caller.of(request), limit, offset);
    }

    @GetMapping("/{id}")
    public JsonNode get(HttpServletRequest request, @PathVariable("id") String id) {
        return questions.get(Caller.of(request), checkId(id));
    }

    @DeleteMapping("/{id}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void delete(HttpServletRequest request, @PathVariable("id") String id) {
        questions.delete(Caller.of(request), checkId(id));
    }

    static String checkId(String id) {
        if (id == null || !id.matches("[A-Za-z0-9_-]{1,64}")) {
            throw new ApiException(400, "A valid question id is required");
        }
        return id;
    }

    static List<String> supportedStrategies() {
        return List.copyOf(QuestionService.STRATEGIES);
    }
}
