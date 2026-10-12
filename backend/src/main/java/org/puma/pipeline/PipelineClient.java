package org.puma.pipeline;

import java.io.IOException;
import org.puma.api.ApiException;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.http.client.ClientHttpResponse;
import org.springframework.stereotype.Service;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

@Service
public class PipelineClient {
    private final RestClient client;
    private final ObjectMapper mapper;

    public PipelineClient(RestClient pipelineRestClient, ObjectMapper mapper) {
        this.client = pipelineRestClient;
        this.mapper = mapper;
    }

    public JsonNode get(String path) {
        return json(client.get().uri(path));
    }

    public JsonNode records(String split, int limit, int offset) {
        return json(client.get().uri(builder -> {
            builder.path("/v1/datasets/records").queryParam("limit", limit).queryParam("offset", offset);
            if (split != null) {
                builder.queryParam("split", split);
            }
            return builder.build();
        }));
    }

    public JsonNode post(String path, Object body) {
        return json(client.post().uri(path).contentType(MediaType.APPLICATION_JSON).body(body));
    }

    public ResponseEntity<byte[]> image(String recordId) {
        try {
            return client.get().uri(builder -> builder.path("/v1/datasets/image")
                    .queryParam("record_id", "{record_id}").build(recordId)).exchange((request, response) -> {
                        if (!response.getStatusCode().is2xxSuccessful()) {
                            throw upstreamError(response);
                        }
                        MediaType type = response.getHeaders().getContentType();
                        if (type == null || !isImage(type.toString())) {
                            throw new ApiException(502, "Pipeline returned an invalid image response");
                        }
                        byte[] body = response.getBody().readNBytes(10 * 1024 * 1024 + 1);
                        if (body.length == 0 || body.length > 10 * 1024 * 1024) {
                            throw new ApiException(502, "Pipeline returned an invalid image response");
                        }
                        return ResponseEntity.ok().contentType(type)
                                .header(HttpHeaders.CACHE_CONTROL, "no-store")
                                .header("X-Content-Type-Options", "nosniff").body(body);
                    });
        } catch (ResourceAccessException exception) {
            throw new ApiException(504, "Pipeline is unavailable or timed out");
        } catch (RestClientException exception) {
            throw new ApiException(502, "Invalid pipeline response");
        }
    }

    private JsonNode json(RestClient.RequestHeadersSpec<?> request) {
        try {
            JsonNode body = retrieve(request).body(JsonNode.class);
            if (body == null || body.isNull()) {
                throw new ApiException(502, "Pipeline returned an empty response");
            }
            return body;
        } catch (ResourceAccessException exception) {
            throw new ApiException(504, "Pipeline is unavailable or timed out");
        } catch (RestClientException exception) {
            throw new ApiException(502, "Invalid pipeline response");
        }
    }

    private RestClient.ResponseSpec retrieve(RestClient.RequestHeadersSpec<?> request) {
        return request.retrieve().onStatus(status -> !status.is2xxSuccessful(), (req, response) -> {
            throw upstreamError(response);
        });
    }

    private ApiException upstreamError(ClientHttpResponse response) throws IOException {
        int status = response.getStatusCode().value();
        if (status < 400 || status > 599) {
            status = 502;
        }
        String detail = "Pipeline request failed";
        try {
            JsonNode body = mapper.readTree(response.getBody().readNBytes(8192));
            JsonNode message = body == null ? null : body.get("detail");
            if (message != null && message.isTextual()) {
                String candidate = message.asString();
                if (safeDetail(candidate)) {
                    detail = candidate;
                }
            }
        } catch (IOException | RuntimeException ignored) {
            // Raw upstream errors can contain credentials, HTML, or stack traces.
        }
        return new ApiException(status, detail);
    }

    private static boolean safeDetail(String value) {
        String lower = value.toLowerCase(java.util.Locale.ROOT);
        return !value.isBlank() && value.length() <= 500 && value.indexOf('\n') < 0 && value.indexOf('\r') < 0
                && !lower.contains("bearer ") && !lower.contains("sk-") && !lower.contains("traceback")
                && !lower.contains("api_key=") && !lower.contains("api_key:")
                && !lower.contains("authorization:") && !lower.contains("password=");
    }

    public static boolean isImage(String type) {
        return "image/png".equals(type) || "image/jpeg".equals(type) || "image/webp".equals(type);
    }
}
