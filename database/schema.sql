CREATE DATABASE IF NOT EXISTS ai_question_generator
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE ai_question_generator;

CREATE TABLE IF NOT EXISTS question_generations (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    input_type VARCHAR(20) NOT NULL,
    topic VARCHAR(255) NOT NULL,
    additional_comment TEXT NULL,
    question_count INT NOT NULL,
    difficulty VARCHAR(20) NOT NULL,
    question_format VARCHAR(30) NOT NULL,
    source_filename VARCHAR(255) NULL,
    source_file_size_bytes BIGINT NULL,
    system_prompt_used TEXT NOT NULL,
    summary TEXT NULL,
    rag_used BOOLEAN NOT NULL DEFAULT FALSE,
    sources_json TEXT NULL,
    created_at DATETIME(6) NOT NULL,
    INDEX idx_generations_created_at (created_at DESC)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS generated_questions (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    generation_id BIGINT NOT NULL,
    question_number INT NOT NULL,
    question_text TEXT NOT NULL,
    question_type VARCHAR(30) NOT NULL,
    options_json TEXT NULL,
    correct_answer TEXT NOT NULL,
    explanation TEXT NULL,
    CONSTRAINT fk_generated_questions_generation
        FOREIGN KEY (generation_id)
        REFERENCES question_generations(id)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
