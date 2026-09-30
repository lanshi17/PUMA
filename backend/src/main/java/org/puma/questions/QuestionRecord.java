package org.puma.questions;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Index;
import jakarta.persistence.Table;
import java.time.Instant;

@Entity
@Table(name = "question_records", indexes = @Index(name = "idx_question_owner", columnList = "ownerEmail, createdAt"))
public class QuestionRecord {
    @Id
    @Column(length = 36)
    private String id;

    @Column(nullable = false)
    private Instant createdAt;

    /** Mailbox that asked the question; history is only ever visible to its own owner. */
    @Column(nullable = false, length = 254)
    private String ownerEmail;

    @Column(nullable = false, columnDefinition = "TEXT")
    private String responseJson;

    protected QuestionRecord() {}

    public QuestionRecord(String id, Instant createdAt, String ownerEmail, String responseJson) {
        this.id = id;
        this.createdAt = createdAt;
        this.ownerEmail = ownerEmail;
        this.responseJson = responseJson;
    }

    public String getResponseJson() {
        return responseJson;
    }
}
