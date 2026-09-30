/*
 * End-to-end probe for the published Java SDK, driven by scripts/smoke_api.py against a live
 * backend. Single-file source launch:
 *   java -cp <puma-sdk.jar>:<jackson jars> scripts/sdk_smoke.java <baseUrl> <email> <imagePath>
 * Prints one JSON line so the caller can assert on the result.
 */

import java.nio.file.Path;
import java.time.Duration;
import java.util.List;
import java.util.Locale;
import org.puma.sdk.PumaClient;
import org.puma.sdk.Split;
import org.puma.sdk.Strategy;
import org.puma.sdk.model.Answer;
import org.puma.sdk.model.Experiment;
import org.puma.sdk.model.ExperimentRequest;
import org.puma.sdk.model.Health;
import org.puma.sdk.model.QuestionPage;
import org.puma.sdk.model.RecordPage;
import org.puma.sdk.model.StrategyInfo;

class sdk_smoke {
    public static void main(String[] args) {
        String baseUrl = args[0];
        String email = args[1];
        Path image = Path.of(args[2]);

        try (PumaClient client = PumaClient.builder().baseUrl(baseUrl).email(email).build()) {
            Health health = client.health();
            require(health.providerConfigured(), "health reports no configured provider: " + health);

            require(email.equals(client.me().email()), "token belongs to the wrong mailbox");

            List<StrategyInfo> strategies = client.strategies();
            require(strategies.size() == 4, "expected four strategies, got " + strategies.size());
            require(strategies.get(3).strategy() == Strategy.TOOL_VQA && strategies.get(3).needsMeasurementWeights(),
                    "tool_vqa should require trained measurement weights");

            Answer answer = client.ask(image, "SDK smoke question", Strategy.DIRECT_VQA);
            require(answer.id() != null && !answer.id().isBlank(), "answer has no id");
            require(answer.didAbstain(), "the fixture must abstain");
            require(answer.metrics() != null && answer.metrics().calls() == 1,
                    "direct_vqa should cost exactly one provider call");
            require(answer.createdAtInstant() != null, "created_at should parse as an instant");

            QuestionPage history = client.history(5, 0);
            require(history.totalCount() >= 1, "history should contain the new answer");
            require(history.itemsOrEmpty().get(0).id().equals(answer.id()), "newest history entry should be the new answer");

            RecordPage records = client.records(Split.VALIDATION, 2, 0);
            require(records.recordsOrEmpty().size() == 2, "expected two validation records");
            require(records.totalCount() == 3, "expected three validation records in total");
            long imageBytes = client.datasetImage(records.recordsOrEmpty().get(0).id()).length;
            require(imageBytes > 0, "dataset image was empty");

            Experiment queued = client.startExperiment(
                    ExperimentRequest.validation(List.of(Strategy.DIRECT_VQA), 1));
            require(!queued.isTerminal(), "a fresh run should not be terminal");
            Experiment finished = client.awaitExperiment(queued.id(), Duration.ofSeconds(60));
            require(finished.isTerminal() && !finished.isFailed(), "run did not complete: " + finished.status());
            Experiment.Result result = finished.result("direct_vqa");
            require(result != null && result.n() == 1, "expected one scored direct_vqa item");
            require(result.coverage() != null && result.coverage() == 0.0,
                    "references are withheld, so coverage must stay zero");

            System.out.println(String.format(Locale.ROOT,
                    "{\"skipped\":false,\"authenticated_as\":\"%s\",\"strategies\":%d,\"answer_id\":\"%s\","
                            + "\"answer_abstained\":%b,\"answer_calls\":%d,\"history_total\":%d,"
                            + "\"records_returned\":%d,\"records_total\":%d,\"image_bytes\":%d,"
                            + "\"experiment_status\":\"%s\",\"experiment_items\":%d,\"coverage\":%.1f}",
                    client.me().email(), strategies.size(), answer.id(), answer.didAbstain(),
                    answer.metrics().calls(), history.totalCount(), records.recordsOrEmpty().size(),
                    records.totalCount(), imageBytes, finished.status(), result.n(), result.coverage()));
        }
    }

    private static void require(boolean condition, String message) {
        if (!condition) {
            throw new IllegalStateException(message);
        }
    }
}
