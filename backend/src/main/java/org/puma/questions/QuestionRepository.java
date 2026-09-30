package org.puma.questions;

import java.util.List;
import java.util.Optional;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;

public interface QuestionRepository extends JpaRepository<QuestionRecord, String> {
    /** Stable newest-first ordering, so offset pagination cannot repeat or skip rows. */
    List<QuestionRecord> findByOwnerEmailOrderByCreatedAtDescIdDesc(String ownerEmail, Pageable pageable);

    long countByOwnerEmail(String ownerEmail);

    Optional<QuestionRecord> findByIdAndOwnerEmail(String id, String ownerEmail);
}
