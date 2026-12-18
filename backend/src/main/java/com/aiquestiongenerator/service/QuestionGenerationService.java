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

import java.util.*;

@Service
public class QuestionGenerationService {

    private static final Set<String> ALLOWED_DOCUMENT_EXTENSIONS = Set.of("pdf", "txt", "md", "csv");
    private static final Set<String> ALLOWED_IMAGE_EXTENSIONS = Set.of("png", "jpg", "jpeg", "webp");

    private final QuestionGenerationRepository repository;
    private final PromptBuilderService promptBuilderService;
    private final AiServiceClient aiServiceClient;
    private final AppProperties appProperties;
    private final ObjectMapper objectMapper;

    public QuestionGenerationService(
            QuestionGenerationRepository repository,
            PromptBuilderService promptBuilderService,
            AiServiceClient aiServiceClient,
            AppProperties appProperties,
            ObjectMapper objectMapper
    ) {
        this.repository = repository;
        this.promptBuilderService = promptBuilderService;
        this.aiServiceClient = aiServiceClient;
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
            MultipartFile file,
            MultipartFile image
    ) {
        String difficulty = normalizeOrDefault(difficultyRaw, "MEDIUM");
        String questionFormat = normalizeOrDefault(questionFormatRaw, "MIXED");

        if (questionCount < 1 || questionCount > 50) {
            throw new IllegalArgumentException("Number of questions must be between 1 and 50.");
        }

        // Auto-detect image uploads sent through the unified "file" field
        MultipartFile documentFile = file;
        MultipartFile imageFile = image;
        if ((imageFile == null || imageFile.isEmpty())
                && documentFile != null && !documentFile.isEmpty()) {
            String ext = extractExtension(documentFile.getOriginalFilename());
            if (ALLOWED_IMAGE_EXTENSIONS.contains(ext)
                    || "IMAGE".equalsIgnoreCase(normalizeOrDefault(inputTypeRaw, ""))) {
                imageFile = documentFile;
                documentFile = null;
            }
        }

        boolean hasDoc = documentFile != null && !documentFile.isEmpty();
        boolean hasImage = imageFile != null && !imageFile.isEmpty();
        boolean hasTopic = topic != null && !topic.isBlank();

        if (!hasTopic && !hasDoc && !hasImage) {
            throw new IllegalArgumentException(
                    "Please enter a topic/title, upload a PDF/document, or attach a photo."
            );
        }

        if (hasDoc) {
            validateUploadedFile(documentFile, "FILE");
        }
        if (hasImage) {
            validateUploadedFile(imageFile, "IMAGE");
        }

        String inputType = resolveInputType(inputTypeRaw, hasDoc, hasImage);

        String docFilename = hasDoc ? documentFile.getOriginalFilename() : null;
        String imgFilename = hasImage ? imageFile.getOriginalFilename() : null;

        String systemPrompt = promptBuilderService.buildSystemPrompt(
                inputType, questionCount, difficulty, questionFormat
        );
        String userPrompt = promptBuilderService.buildUserPrompt(
                inputType, topic, questionCount, difficulty, questionFormat,
                additionalComment, docFilename, imgFilename
        );

        AiServiceResponseDto aiResponse = aiServiceClient.generateQuestions(
                systemPrompt,
                userPrompt,
                questionCount,
                inputType,
                hasDoc ? documentFile : null,
                hasImage ? imageFile : null
        );

        String combinedFilename = buildCombinedFilename(docFilename, imgFilename);
        String resolvedTopic = hasTopic
                ? topic.trim()
                : (aiResponse.detectedTopic() != null && !aiResponse.detectedTopic().isBlank()
                ? aiResponse.detectedTopic().trim()
                : (combinedFilename != null ? combinedFilename : "Generated Questions"));

        Long totalBytes = (hasDoc || hasImage)
                ? (hasDoc ? documentFile.getSize() : 0L) + (hasImage ? imageFile.getSize() : 0L)
                : null;

        QuestionGeneration entity = new QuestionGeneration();
        entity.setInputType(inputType);
        entity.setTopic(resolvedTopic.length() > 255 ? resolvedTopic.substring(0, 255) : resolvedTopic);
        entity.setAdditionalComment(additionalComment != null ? additionalComment.trim() : null);
        entity.setQuestionCount(aiResponse.questions().size());
        entity.setDifficulty(difficulty);
        entity.setQuestionFormat(questionFormat);
        entity.setSourceFilename(combinedFilename);
        entity.setSourceFileSizeBytes(totalBytes);
        entity.setSystemPromptUsed(systemPrompt);
        entity.setSummary(aiResponse.summary());
        entity.setRagUsed(Boolean.TRUE.equals(aiResponse.ragUsed()));
        entity.setSourcesJson(serializeSources(aiResponse.sources()));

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
        Map<String, Object> aiHealth = aiServiceClient.checkHealth();
        String aiStatus = String.valueOf(aiHealth.getOrDefault("status", "DOWN"));
        String aiModel = String.valueOf(aiHealth.getOrDefault("model", "qwen2.5:7b"));
        boolean ollamaReachable = Boolean.TRUE.equals(aiHealth.get("ollamaReachable"));
        boolean modelAvailable = Boolean.TRUE.equals(aiHealth.get("modelAvailable"));
        boolean tavilyConfigured = Boolean.TRUE.equals(aiHealth.get("tavilyConfigured"));
        boolean modelReady = "UP".equalsIgnoreCase(aiStatus) && ollamaReachable && modelAvailable;
        return new HealthResponseDto(
                "UP",
                "spring-boot-backend",
                aiStatus,
                aiModel,
                modelReady,
                tavilyConfigured,
                appProperties.getUpload().getMaxFileSizeMb()
        );
    }

    private String resolveInputType(String inputTypeRaw, boolean hasDoc, boolean hasImage) {
        if (hasDoc && hasImage) {
            return "COMBINED";
        }
        if (hasDoc) {
            return "FILE";
        }
        if (hasImage) {
            return "IMAGE";
        }
        String normalized = normalizeOrDefault(inputTypeRaw, "TOPIC");
        if (!Set.of("TOPIC", "FILE", "IMAGE", "COMBINED").contains(normalized)) {
            throw new IllegalArgumentException("inputType must be TOPIC, FILE, IMAGE, or COMBINED.");
        }
        return "TOPIC";
    }

    private String buildCombinedFilename(String docFilename, String imgFilename) {
        List<String> names = new ArrayList<>();
        if (docFilename != null && !docFilename.isBlank()) {
            names.add(docFilename);
        }
        if (imgFilename != null && !imgFilename.isBlank()) {
            names.add(imgFilename);
        }
        if (names.isEmpty()) {
            return null;
        }
        String joined = String.join(" + ", names);
        return joined.length() > 255 ? joined.substring(0, 255) : joined;
    }

    private void validateUploadedFile(MultipartFile file, String expectedType) {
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

        if ("IMAGE".equals(expectedType) && !ALLOWED_IMAGE_EXTENSIONS.contains(ext)) {
            throw new IllegalArgumentException(
                    "Invalid photo format. Allowed image formats: PNG, JPG, JPEG, WEBP."
            );
        }

        if ("FILE".equals(expectedType) && !ALLOWED_DOCUMENT_EXTENSIONS.contains(ext)) {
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

    private String serializeSources(List<RagSourceDto> sources) {
        if (sources == null || sources.isEmpty()) {
            return "[]";
        }
        try {
            return objectMapper.writeValueAsString(sources);
        } catch (JsonProcessingException ex) {
            return "[]";
        }
    }

    private List<RagSourceDto> deserializeSources(String sourcesJson) {
        if (sourcesJson == null || sourcesJson.isBlank()) {
            return Collections.emptyList();
        }
        try {
            return objectMapper.readValue(sourcesJson, new TypeReference<>() {});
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
                entity.getSummary(),
                entity.isRagUsed(),
                deserializeSources(entity.getSourcesJson()),
                entity.getCreatedAt(),
                questionDtos
        );
    }
}
