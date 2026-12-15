package com.aiquestiongenerator.service;

import com.aiquestiongenerator.config.AppProperties;
import com.aiquestiongenerator.dto.*;
import com.aiquestiongenerator.entity.GeneratedQuestion;
import com.aiquestiongenerator.entity.QuestionGeneration;
import com.aiquestiongenerator.exception.AiServiceException;
import com.aiquestiongenerator.exception.ResourceNotFoundException;
import com.aiquestiongenerator.repository.QuestionGenerationRepository;
import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.multipart.MultipartFile;

import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

@Service
public class QuestionGenerationService {

    private static final Set<String> ALLOWED_DOCUMENT_EXTENSIONS = Set.of("pdf", "txt", "md", "csv");
    private static final Set<String> ALLOWED_IMAGE_EXTENSIONS = Set.of("png", "jpg", "jpeg", "webp");

    private final QuestionGenerationRepository repository;
    private final PromptBuilderService promptBuilderService;
    private final AiServiceClient aiServiceClient;
    private final DirectGeminiClient directGeminiClient;
    private final AppProperties appProperties;
    private final ObjectMapper objectMapper;

    public QuestionGenerationService(
            QuestionGenerationRepository repository,
            PromptBuilderService promptBuilderService,
            AiServiceClient aiServiceClient,
            DirectGeminiClient directGeminiClient,
            AppProperties appProperties,
            ObjectMapper objectMapper
    ) {
        this.repository = repository;
        this.promptBuilderService = promptBuilderService;
        this.aiServiceClient = aiServiceClient;
        this.directGeminiClient = directGeminiClient;
        this.appProperties = appProperties;
        this.objectMapper = objectMapper;
    }

    @Transactional
    public GenerationResponseDto generateAndSave(
            String inputTypeRaw,
            String topic,
            int questionCount,
            String difficultyRaw,
            String questionFormatRaw,
            String additionalComment,
            MultipartFile file
    ) {
        String inputType = normalizeInputType(inputTypeRaw);
        String difficulty = normalizeOrDefault(difficultyRaw, "MEDIUM");
        String questionFormat = normalizeOrDefault(questionFormatRaw, "MIXED");

        if (questionCount < 1 || questionCount > 50) {
            throw new IllegalArgumentException("Number of questions must be between 1 and 50.");
        }

        boolean hasFile = file != null && !file.isEmpty();
        if ("TOPIC".equals(inputType) && (topic == null || topic.isBlank())) {
            throw new IllegalArgumentException("Please enter a topic name.");
        }
        if (("FILE".equals(inputType) || "IMAGE".equals(inputType)) && !hasFile) {
            throw new IllegalArgumentException(
                    "FILE".equals(inputType)
                            ? "Please upload a PDF or document file."
                            : "Please upload a photo/image."
            );
        }

        if (hasFile) {
            validateUploadedFile(file, inputType);
        }

        String filename = hasFile ? file.getOriginalFilename() : null;
        String systemPrompt = promptBuilderService.buildSystemPrompt(
                inputType, questionCount, difficulty, questionFormat
        );
        String userPrompt = promptBuilderService.buildUserPrompt(
                inputType, topic, questionCount, difficulty, questionFormat, additionalComment, filename
        );

        AiServiceResponseDto aiResponse = appProperties.getAi().isDirectGemini()
                ? directGeminiClient.generateQuestions(
                        systemPrompt, userPrompt, questionCount, hasFile ? file : null
                )
                : aiServiceClient.generateQuestions(
                        systemPrompt, userPrompt, questionCount, inputType, hasFile ? file : null
                );

        String resolvedTopic = (topic != null && !topic.isBlank())
                ? topic.trim()
                : (aiResponse.detectedTopic() != null && !aiResponse.detectedTopic().isBlank()
                ? aiResponse.detectedTopic().trim()
                : (filename != null ? filename : "Generated Questions"));

        QuestionGeneration entity = new QuestionGeneration();
        entity.setInputType(inputType);
        entity.setTopic(resolvedTopic.length() > 255 ? resolvedTopic.substring(0, 255) : resolvedTopic);
        entity.setAdditionalComment(additionalComment != null ? additionalComment.trim() : null);
        entity.setQuestionCount(aiResponse.questions().size());
        entity.setDifficulty(difficulty);
        entity.setQuestionFormat(questionFormat);
        entity.setSourceFilename(filename);
        entity.setSourceFileSizeBytes(hasFile ? file.getSize() : null);
        entity.setSystemPromptUsed(systemPrompt);
        entity.setSummary(aiResponse.summary());

        for (QuestionItemDto item : aiResponse.questions()) {
            GeneratedQuestion q = new GeneratedQuestion();
            q.setQuestionNumber(item.questionNumber());
            q.setQuestionText(item.questionText());
            q.setQuestionType(item.questionType() != null ? item.questionType() : questionFormat);
            q.setOptionsJson(serializeOptions(item.options()));
            q.setCorrectAnswer(item.correctAnswer());
            q.setExplanation(item.explanation());
            entity.addQuestion(q);
        }

        QuestionGeneration saved = repository.save(entity);
        return toResponseDto(saved);
    }

    @Transactional(readOnly = true)
    public List<GenerationHistoryItemDto> getHistory() {
        return repository.findTop20ByOrderByCreatedAtDesc().stream()
                .map(g -> new GenerationHistoryItemDto(
                        g.getId(),
                        g.getInputType(),
                        g.getTopic(),
                        g.getQuestionCount(),
                        g.getDifficulty(),
                        g.getQuestionFormat(),
                        g.getSourceFilename(),
                        g.getCreatedAt()
                ))
                .toList();
    }

    @Transactional(readOnly = true)
    public GenerationResponseDto getById(Long id) {
        QuestionGeneration generation = repository.findById(id)
                .orElseThrow(() -> new ResourceNotFoundException("Question generation with id " + id + " not found."));
        return toResponseDto(generation);
    }

    @Transactional
    public void deleteById(Long id) {
        if (!repository.existsById(id)) {
            throw new ResourceNotFoundException("Question generation with id " + id + " not found.");
        }
        repository.deleteById(id);
    }

    public HealthResponseDto getSystemHealth() {
        if (appProperties.getAi().isDirectGemini()) {
            return new HealthResponseDto(
                    "UP",
                    "spring-boot-backend",
                    "DIRECT_GEMINI",
                    appProperties.getGemini().isConfigured(),
                    appProperties.getUpload().getMaxFileSizeMb()
            );
        }

        Map<String, Object> aiHealth = aiServiceClient.checkHealth();
        String aiStatus = String.valueOf(aiHealth.getOrDefault("status", "DOWN"));
        boolean apiKeyConfigured = Boolean.TRUE.equals(aiHealth.get("apiKeyConfigured"));
        return new HealthResponseDto(
                "UP",
                "spring-boot-backend",
                aiStatus,
                apiKeyConfigured,
                appProperties.getUpload().getMaxFileSizeMb()
        );
    }

    private void validateUploadedFile(MultipartFile file, String inputType) {
        long maxBytes = appProperties.getUpload().getMaxFileSizeBytes();
        int maxMb = appProperties.getUpload().getMaxFileSizeMb();

        if (file.getSize() > maxBytes) {
            throw new AiServiceException(
                    HttpStatus.PAYLOAD_TOO_LARGE,
                    "Uploaded file or photo exceeds the maximum allowed size of " + maxMb + " MB."
            );
        }

        String filename = file.getOriginalFilename();
        String ext = extractExtension(filename);

        if ("IMAGE".equals(inputType) && !ALLOWED_IMAGE_EXTENSIONS.contains(ext)) {
            throw new IllegalArgumentException(
                    "Invalid photo format. Allowed image formats: PNG, JPG, JPEG, WEBP."
            );
        }

        if ("FILE".equals(inputType) && !ALLOWED_DOCUMENT_EXTENSIONS.contains(ext)) {
            throw new IllegalArgumentException(
                    "Invalid document format. Allowed document formats: PDF, TXT, MD, CSV."
            );
        }
    }

    private String extractExtension(String filename) {
        if (filename == null || !filename.contains(".")) {
            return "";
        }
        return filename.substring(filename.lastIndexOf('.') + 1).toLowerCase(Locale.ROOT);
    }

    private String normalizeInputType(String inputTypeRaw) {
        String normalized = normalizeOrDefault(inputTypeRaw, "TOPIC");
        if (!Set.of("TOPIC", "FILE", "IMAGE").contains(normalized)) {
            throw new IllegalArgumentException("inputType must be one of TOPIC, FILE, or IMAGE.");
        }
        return normalized;
    }

    private String normalizeOrDefault(String value, String fallback) {
        if (value == null || value.isBlank()) {
            return fallback;
        }
        return value.trim().toUpperCase(Locale.ROOT);
    }

    private String serializeOptions(List<String> options) {
        if (options == null || options.isEmpty()) {
            return "[]";
        }
        try {
            return objectMapper.writeValueAsString(options);
        } catch (JsonProcessingException ex) {
            return "[]";
        }
    }

    private List<String> deserializeOptions(String optionsJson) {
        if (optionsJson == null || optionsJson.isBlank()) {
            return Collections.emptyList();
        }
        try {
            return objectMapper.readValue(optionsJson, new TypeReference<>() {});
        } catch (JsonProcessingException ex) {
            return Collections.emptyList();
        }
    }

    private GenerationResponseDto toResponseDto(QuestionGeneration entity) {
        List<QuestionItemDto> questionDtos = entity.getQuestions().stream()
                .map(q -> new QuestionItemDto(
                        q.getQuestionNumber(),
                        q.getQuestionText(),
                        q.getQuestionType(),
                        deserializeOptions(q.getOptionsJson()),
                        q.getCorrectAnswer(),
                        q.getExplanation()
                ))
                .toList();

        return new GenerationResponseDto(
                entity.getId(),
                entity.getInputType(),
                entity.getTopic(),
                entity.getAdditionalComment(),
                entity.getQuestionCount(),
                entity.getDifficulty(),
                entity.getQuestionFormat(),
                entity.getSourceFilename(),
                entity.getSourceFileSizeBytes(),
                entity.getSystemPromptUsed(),
                entity.getSummary(),
                entity.getCreatedAt(),
                questionDtos
        );
    }
}
