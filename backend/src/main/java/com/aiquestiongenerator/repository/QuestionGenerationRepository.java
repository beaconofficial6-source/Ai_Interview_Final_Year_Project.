package com.aiquestiongenerator.repository;

import com.aiquestiongenerator.entity.QuestionGeneration;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;

public interface QuestionGenerationRepository extends JpaRepository<QuestionGeneration, Long> {

    List<QuestionGeneration> findTop20ByOrderByCreatedAtDesc();
}
