package org.puma.questions;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;

@Entity
@Table(name = "question_records")
public class QuestionRecord {
    @Id
    @Column(length = 36)
    private String id;

    @Column(nullable = false)
    private Instant createdAt;

    @Column(nullable = false, columnDefinition = "TEXT")
    private String responseJson;

    protected QuestionRecord() {}

    public QuestionRecord(String id, Instant createdAt, String responseJson) {
        this.id = id;
        this.createdAt = createdAt;
        this.responseJson = responseJson;
    }

    public String getResponseJson() {
        return responseJson;
    }
}
