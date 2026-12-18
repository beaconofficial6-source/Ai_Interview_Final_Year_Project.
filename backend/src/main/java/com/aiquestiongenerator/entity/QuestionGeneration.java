package com.aiquestiongenerator.entity;

import jakarta.persistence.*;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;

@Entity
@Table(name = "question_generations")
public class QuestionGeneration {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "input_type", nullable = false, length = 20)
    private String inputType;

    @Column(name = "topic", nullable = false, length = 255)
    private String topic;

    @Column(name = "additional_comment", columnDefinition = "TEXT")
    private String additionalComment;

    @Column(name = "question_count", nullable = false)
    private int questionCount;

    @Column(name = "difficulty", nullable = false, length = 20)
    private String difficulty;

    @Column(name = "question_format", nullable = false, length = 30)
    private String questionFormat;

    @Column(name = "source_filename", length = 255)
    private String sourceFilename;

    @Column(name = "source_file_size_bytes")
    private Long sourceFileSizeBytes;

    @Column(name = "system_prompt_used", nullable = false, columnDefinition = "TEXT")
    private String systemPromptUsed;

    @Column(name = "summary", columnDefinition = "TEXT")
    private String summary;

    @Column(name = "rag_used", nullable = false)
    private boolean ragUsed;

    @Column(name = "sources_json", columnDefinition = "TEXT")
    private String sourcesJson;

    @Column(name = "created_at", nullable = false, updatable = false)
    private Instant createdAt;

    @OneToMany(mappedBy = "generation", cascade = CascadeType.ALL, orphanRemoval = true, fetch = FetchType.EAGER)
    @OrderBy("questionNumber ASC")
    private List<GeneratedQuestion> questions = new ArrayList<>();

    @PrePersist
    protected void onCreate() {
        if (this.createdAt == null) {
            this.createdAt = Instant.now();
        }
    }

    public void addQuestion(GeneratedQuestion question) {
        question.setGeneration(this);
        this.questions.add(question);
    }

    public Long getId() {
        return id;
    }

    public String getInputType() {
        return inputType;
    }

    public void setInputType(String inputType) {
        this.inputType = inputType;
    }

    public String getTopic() {
        return topic;
    }

    public void setTopic(String topic) {
        this.topic = topic;
    }

    public String getAdditionalComment() {
        return additionalComment;
    }

    public void setAdditionalComment(String additionalComment) {
        this.additionalComment = additionalComment;
    }

    public int getQuestionCount() {
        return questionCount;
    }

    public void setQuestionCount(int questionCount) {
        this.questionCount = questionCount;
    }

    public String getDifficulty() {
        return difficulty;
    }

    public void setDifficulty(String difficulty) {
        this.difficulty = difficulty;
    }

    public String getQuestionFormat() {
        return questionFormat;
    }

    public void setQuestionFormat(String questionFormat) {
        this.questionFormat = questionFormat;
    }

    public String getSourceFilename() {
        return sourceFilename;
    }

    public void setSourceFilename(String sourceFilename) {
        this.sourceFilename = sourceFilename;
    }

    public Long getSourceFileSizeBytes() {
        return sourceFileSizeBytes;
    }

    public void setSourceFileSizeBytes(Long sourceFileSizeBytes) {
        this.sourceFileSizeBytes = sourceFileSizeBytes;
    }

    public String getSystemPromptUsed() {
        return systemPromptUsed;
    }

    public void setSystemPromptUsed(String systemPromptUsed) {
        this.systemPromptUsed = systemPromptUsed;
    }

    public String getSummary() {
        return summary;
    }

    public void setSummary(String summary) {
        this.summary = summary;
    }

    public boolean isRagUsed() {
        return ragUsed;
    }

    public void setRagUsed(boolean ragUsed) {
        this.ragUsed = ragUsed;
    }

    public String getSourcesJson() {
        return sourcesJson;
    }

    public void setSourcesJson(String sourcesJson) {
        this.sourcesJson = sourcesJson;
    }

    public Instant getCreatedAt() {
        return createdAt;
    }

    public void setCreatedAt(Instant createdAt) {
        this.createdAt = createdAt;
    }

    public List<GeneratedQuestion> getQuestions() {
        return questions;
    }

    public void setQuestions(List<GeneratedQuestion> questions) {
        this.questions = questions;
    }
}
