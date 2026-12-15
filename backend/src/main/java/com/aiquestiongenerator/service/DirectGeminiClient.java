package com.aiquestiongenerator.service;

import com.aiquestiongenerator.config.AppProperties;
import com.aiquestiongenerator.dto.AiServiceResponseDto;
import com.aiquestiongenerator.dto.QuestionItemDto;
import com.aiquestiongenerator.exception.AiServiceException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Service;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientResponseException;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.*;

@Service
public class DirectGeminiClient {

    private static final Map<String, String> EXTENSION_TO_MIME = Map.of(
            "pdf", "application/pdf",
            "png", "image/png",
            "jpg", "image/jpeg",
            "jpeg", "image/jpeg",
            "webp", "image/webp"
    );

    private static final Set<String> TEXT_EXTENSIONS = Set.of("txt", "md", "csv");

    private final RestClient geminiRestClient;
    private final AppProperties appProperties;
    private final ObjectMapper objectMapper;

    public DirectGeminiClient(
            @Qualifier("geminiRestClient") RestClient geminiRestClient,
            AppProperties appProperties,
            ObjectMapper objectMapper
    ) {
        this.geminiRestClient = geminiRestClient;
        this.appProperties = appProperties;
        this.objectMapper = objectMapper;
    }

    public AiServiceResponseDto generateQuestions(
            String systemPrompt,
            String userPrompt,
            int questionCount,
            MultipartFile file
    ) {
        AppProperties.Gemini gemini = appProperties.getGemini();
        if (!gemini.isConfigured()) {
            throw new AiServiceException(
                    HttpStatus.SERVICE_UNAVAILABLE,
                    "GEMINI_API_KEY is not configured in .env."
            );
        }

        List<Map<String, Object>> parts = new ArrayList<>();
        StringBuilder combinedUserPrompt = new StringBuilder(userPrompt.trim());

        if (file != null && !file.isEmpty()) {
            appendFilePart(file, parts, combinedUserPrompt);
        }

        // Put text prompt in parts
        parts.add(0, Map.of("text", combinedUserPrompt.toString()));

        Map<String, Object> requestBody = buildRequestBody(systemPrompt, parts);
        String model = gemini.getModel().trim();

        String rawResponse;
        try {
            rawResponse = geminiRestClient.post()
                    .uri("/v1beta/models/{model}:generateContent", model)
                    .header("x-goog-api-key", gemini.getApiKey().trim())
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(requestBody)
                    .retrieve()
                    .body(String.class);
        } catch (RestClientResponseException ex) {
            HttpStatus status = HttpStatus.resolve(ex.getStatusCode().value());
            if (status == null) {
                status = HttpStatus.BAD_GATEWAY;
            }
            String message = extractGeminiErrorMessage(ex.getResponseBodyAsString());
            throw new AiServiceException(
                    status,
                    message != null ? "Gemini API error: " + message : "Gemini API error: " + ex.getStatusText()
            );
        } catch (ResourceAccessException ex) {
            throw new AiServiceException(
                    HttpStatus.SERVICE_UNAVAILABLE,
                    "Unable to reach external Gemini API. Check your internet connection."
            );
        }

        return parseGeminiResponse(rawResponse, questionCount);
    }

    private void appendFilePart(
            MultipartFile file,
            List<Map<String, Object>> parts,
            StringBuilder combinedUserPrompt
    ) {
        String filename = file.getOriginalFilename() != null ? file.getOriginalFilename() : "upload";
        String ext = extractExtension(filename);

        try {
            byte[] bytes = file.getBytes();
            if (TEXT_EXTENSIONS.contains(ext)) {
                String textContent = new String(bytes, StandardCharsets.UTF_8).trim();
                if (textContent.isEmpty()) {
                    throw new IllegalArgumentException("Uploaded document contains no readable text.");
                }
                if (textContent.length() > 30000) {
                    textContent = textContent.substring(0, 30000);
                }
                combinedUserPrompt.append("\n\n[Uploaded Document (")
                        .append(filename)
                        .append(") Content]:\n")
                        .append(textContent);
                return;
            }

            String mimeType = EXTENSION_TO_MIME.getOrDefault(
                    ext,
                    file.getContentType() != null ? file.getContentType() : "application/octet-stream"
            );
            String base64 = Base64.getEncoder().encodeToString(bytes);
            parts.add(Map.of(
                    "inline_data", Map.of(
                            "mime_type", mimeType,
                            "data", base64
                    )
            ));
        } catch (IOException ex) {
            throw new AiServiceException(HttpStatus.BAD_REQUEST, "Failed to read uploaded file.");
        }
    }

    private Map<String, Object> buildRequestBody(String systemPrompt, List<Map<String, Object>> parts) {
        Map<String, Object> questionItemSchema = Map.of(
                "type", "OBJECT",
                "properties", Map.of(
                        "questionNumber", Map.of("type", "INTEGER"),
                        "questionText", Map.of("type", "STRING"),
                        "questionType", Map.of("type", "STRING"),
                        "options", Map.of("type", "ARRAY", "items", Map.of("type", "STRING")),
                        "correctAnswer", Map.of("type", "STRING"),
                        "explanation", Map.of("type", "STRING")
                ),
                "required", List.of("questionNumber", "questionText", "questionType", "options", "correctAnswer", "explanation")
        );

        Map<String, Object> responseSchema = Map.of(
                "type", "OBJECT",
                "properties", Map.of(
                        "detectedTopic", Map.of("type", "STRING"),
                        "summary", Map.of("type", "STRING"),
                        "questions", Map.of("type", "ARRAY", "items", questionItemSchema)
                ),
                "required", List.of("detectedTopic", "summary", "questions")
        );

        Map<String, Object> body = new LinkedHashMap<>();
        body.put("system_instruction", Map.of("parts", List.of(Map.of("text", systemPrompt))));
        body.put("contents", List.of(Map.of("role", "user", "parts", parts)));
        body.put("generationConfig", Map.of(
                "temperature", 0.6,
                "responseMimeType", "application/json",
                "responseSchema", responseSchema
        ));
        return body;
    }

    private AiServiceResponseDto parseGeminiResponse(String rawResponse, int questionCount) {
        if (rawResponse == null || rawResponse.isBlank()) {
            throw new AiServiceException(HttpStatus.BAD_GATEWAY, "Gemini returned an empty response.");
        }

        try {
            JsonNode root = objectMapper.readTree(rawResponse);
            JsonNode textNode = root.path("candidates").path(0).path("content").path("parts").path(0).path("text");
            if (textNode.isMissingNode() || textNode.asText().isBlank()) {
                throw new AiServiceException(HttpStatus.BAD_GATEWAY, "Gemini response did not contain generated content.");
            }

            String jsonText = stripMarkdownCodeFences(textNode.asText());
            AiServiceResponseDto parsed = objectMapper.readValue(jsonText, AiServiceResponseDto.class);
            if (parsed.questions() == null || parsed.questions().isEmpty()) {
                throw new AiServiceException(HttpStatus.BAD_GATEWAY, "Gemini did not return any questions.");
            }

            List<QuestionItemDto> normalized = new ArrayList<>();
            int limit = Math.min(questionCount, parsed.questions().size());
            for (int i = 0; i < limit; i++) {
                QuestionItemDto q = parsed.questions().get(i);
                normalized.add(new QuestionItemDto(
                        i + 1,
                        q.questionText(),
                        q.questionType() != null && !q.questionType().isBlank() ? q.questionType() : "MCQ",
                        q.options() != null ? q.options() : List.of(),
                        q.correctAnswer(),
                        q.explanation() != null ? q.explanation() : ""
                ));
            }

            return new AiServiceResponseDto(
                    parsed.detectedTopic(),
                    parsed.summary() != null ? parsed.summary() : "",
                    normalized
            );
        } catch (AiServiceException ex) {
            throw ex;
        } catch (Exception ex) {
            throw new AiServiceException(
                    HttpStatus.BAD_GATEWAY,
                    "Failed to parse Gemini JSON output: " + ex.getMessage()
            );
        }
    }

    private String stripMarkdownCodeFences(String text) {
        String trimmed = text.trim();
        if (trimmed.startsWith("```")) {
            int firstNewline = trimmed.indexOf('\n');
            if (firstNewline >= 0) {
                trimmed = trimmed.substring(firstNewline + 1);
            }
            if (trimmed.endsWith("```")) {
                trimmed = trimmed.substring(0, trimmed.length() - 3);
            }
        }
        return trimmed.trim();
    }

    private String extractGeminiErrorMessage(String body) {
        if (body == null || body.isBlank()) {
            return null;
        }
        try {
            JsonNode root = objectMapper.readTree(body);
            if (root.has("error") && root.get("error").has("message")) {
                return root.get("error").get("message").asText();
            }
        } catch (Exception ignored) {
            // Fall back to raw text
        }
        return body;
    }

    private String extractExtension(String filename) {
        int dot = filename.lastIndexOf('.');
        return dot >= 0 ? filename.substring(dot + 1).toLowerCase(Locale.ROOT) : "";
    }
}
