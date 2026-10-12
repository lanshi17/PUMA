package org.puma;

import static org.assertj.core.api.Assertions.assertThat;

import java.lang.reflect.Field;
import java.lang.reflect.Modifier;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.TreeSet;
import org.junit.jupiter.api.Test;
import org.puma.api.ApiErrorCode;
import org.puma.auth.AuthFilter;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.web.bind.annotation.RequestMethod;
import org.springframework.web.servlet.mvc.method.RequestMappingInfo;
import org.springframework.web.servlet.mvc.method.annotation.RequestMappingHandlerMapping;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

/**
 * Keeps `docs/openapi/puma-v1.json` honest. The document is hand-written (the build must stay
 * dependency-free and offline-buildable), so this test fails whenever a route is added, renamed or
 * made public without updating the published contract.
 */
@SpringBootTest(properties = {
        "spring.datasource.url=jdbc:h2:mem:puma-contract;DB_CLOSE_DELAY=-1",
        "spring.jpa.hibernate.ddl-auto=create-drop",
        "puma.auth.required=true", "puma.auth.secret=test-only-secret-that-is-long-enough-1234"
})
class ApiContractTest {
    private static final Set<String> HTTP_METHODS =
            Set.of("get", "post", "put", "patch", "delete", "head", "options", "trace");
    private static final Set<String> KNOWN_CODES = Set.of(
            "invalid_request", "unauthorized", "ineligible_email", "not_found", "payload_too_large",
            "unsupported_media_type", "method_not_allowed", "upstream_unavailable", "upstream_error",
            "internal_error");

    @Autowired
    @org.springframework.beans.factory.annotation.Qualifier("requestMappingHandlerMapping")
    RequestMappingHandlerMapping mappings;
    @Autowired ObjectMapper mapper;

    @Test
    void documentedOperationsMatchServedRoutes() throws Exception {
        JsonNode paths = spec().path("paths");
        Set<String> documented = new TreeSet<>();
        Set<String> publicPaths = new TreeSet<>();
        for (var path : paths.properties()) {
            JsonNode operations = path.getValue();
            for (var operation : operations.properties()) {
                String method = operation.getKey().toLowerCase(Locale.ROOT);
                if (!HTTP_METHODS.contains(method)) {
                    continue;
                }
                documented.add(method.toUpperCase(Locale.ROOT) + " " + path.getKey());
                JsonNode security = operation.getValue().path("security");
                if (security.isArray() && security.isEmpty()) {
                    publicPaths.add(path.getKey());
                }
            }
        }
        assertThat(documented).isNotEmpty();
        assertThat(servedOperations()).isEqualTo(documented);
        assertThat(publicPaths).containsExactlyInAnyOrderElementsOf(AuthFilter.anonymousPaths());
    }

    @Test
    void everyOperationPublishesTheSharedErrorEnvelope() throws Exception {
        int operations = 0;
        for (var path : spec().path("paths").properties()) {
            for (var operation : path.getValue().properties()) {
                String method = operation.getKey().toLowerCase(Locale.ROOT);
                if (!HTTP_METHODS.contains(method)) {
                    continue;
                }
                operations++;
                assertThat(operation.getValue().path("responses").path("default").path("$ref").asString())
                        .as("%s %s must declare the shared error envelope as its default response",
                                method.toUpperCase(Locale.ROOT), path.getKey())
                        .isEqualTo("#/components/responses/DefaultError");
            }
        }
        assertThat(operations).isEqualTo(servedOperations().size());
    }

    @Test
    void errorCodeEnumMatchesThePublishedList() throws Exception {
        List<String> declared = new ArrayList<>();
        for (Field field : ApiErrorCode.class.getDeclaredFields()) {
            if (Modifier.isStatic(field.getModifiers()) && field.getType() == String.class) {
                declared.add((String) field.get(null));
            }
        }
        JsonNode published = spec().path("components").path("schemas").path("Error")
                .path("properties").path("code").path("enum");
        List<String> documented = new ArrayList<>();
        published.forEach(node -> documented.add(node.asString()));
        assertThat(declared).containsExactlyInAnyOrderElementsOf(documented);
        assertThat(KNOWN_CODES).containsExactlyInAnyOrderElementsOf(documented);
    }

    private Set<String> servedOperations() {
        Set<String> served = new TreeSet<>();
        for (var entry : mappings.getHandlerMethods().entrySet()) {
            RequestMappingInfo info = entry.getKey();
            Set<String> verbs = new TreeSet<>();
            for (RequestMethod method : info.getMethodsCondition().getMethods()) {
                verbs.add(method.name());
            }
            for (String pattern : info.getPatternValues()) {
                if (!pattern.startsWith("/api/v1")) {
                    continue;
                }
                // A route without an explicit verb would answer every method; the contract does not allow that.
                assertThat(verbs).as("explicit HTTP method for %s", pattern).isNotEmpty();
                for (String verb : verbs) {
                    served.add(verb + " " + pattern);
                }
            }
        }
        return served;
    }

    private JsonNode spec() throws Exception {
        Path path = Path.of("..", "docs", "openapi", "puma-v1.json").normalize();
        if (!Files.exists(path)) {
            throw new IllegalStateException("OpenAPI document not found at " + path.toAbsolutePath());
        }
        return mapper.readTree(Files.readString(path));
    }
}
