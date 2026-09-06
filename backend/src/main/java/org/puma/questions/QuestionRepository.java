package org.puma.questions;

import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;

public interface QuestionRepository extends JpaRepository<QuestionRecord, String> {
    List<QuestionRecord> findTop50ByOrderByCreatedAtDesc();
}
