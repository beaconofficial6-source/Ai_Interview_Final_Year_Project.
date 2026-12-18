package com.aiquestiongenerator.service;

import com.aiquestiongenerator.dto.AiServiceResponseDto;
import com.aiquestiongenerator.exception.AiServiceException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.core.io.ByteArrayResource;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Service;
import org.springframework.util.LinkedMultiValueMap;
import org.springframework.util.MultiValueMap;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientResponseException;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.util.Map;

@Service
public class AiServiceClient {

    private final RestClient restClient;
    private final ObjectMapper objectMapper;

    public AiServiceClient(@Qualifier("aiServiceRestClient") RestClient aiServiceRestClient, ObjectMapper objectMapper) {
        this.restClient = aiServiceRestClient;
        this.objectMapper = objectMapper;
    }

    public AiServiceResponseDto generateQuestions(
            String systemPrompt,
            String userPrompt,
            int questionCount,
            String inputType,
            MultipartFile documentFile,
            MultipartFile imageFile
    ) {
        MultiValueMap<String, Object> form = new LinkedMultiValueMap<>();
        form.add("system_prompt", systemPrompt);
        form.add("user_prompt", userPrompt);
        form.add("question_count", String.valueOf(questionCount));
        form.add("input_type", inputType);

        appendFilePart(form, "file", documentFile);
        appendFilePart(form, "image", imageFile);

        try {
            AiServiceResponseDto response = restClient.post()
                    .uri("/api/ai/generate-questions")
                    .contentType(MediaType.MULTIPART_FORM_DATA)
                    .body(form)
                    .retrieve()
                    .body(AiServiceResponseDto.class);

            if (response == null || response.questions() == null || response.questions().isEmpty()) {
                throw new AiServiceException(HttpStatus.BAD_GATEWAY, "AI service returned an empty response.");
            }
            return response;
        } catch (RestClientResponseException ex) {
            HttpStatus status = HttpStatus.resolve(ex.getStatusCode().value());
            if (status == null) {
                status = HttpStatus.BAD_GATEWAY;
            }
            String detail = extractDetailMessage(ex.getResponseBodyAsString());
            throw new AiServiceException(status, detail != null ? detail : "AI service error: " + ex.getStatusText());
        } catch (ResourceAccessException ex) {
            throw new AiServiceException(
                    HttpStatus.SERVICE_UNAVAILABLE,
                    "Python FastAPI AI service is unreachable. Make sure it is running on the configured port."
            );
        }
    }

    private void appendFilePart(MultiValueMap<String, Object> form, String fieldName, MultipartFile file) {
        if (file == null || file.isEmpty()) {
            return;
        }
        try {
            byte[] bytes = file.getBytes();
            String originalFilename = file.getOriginalFilename() != null
                    ? file.getOriginalFilename()
                    : fieldName + ".bin";
            MediaType mediaType = file.getContentType() != null
                    ? MediaType.parseMediaType(file.getContentType())
                    : MediaType.APPLICATION_OCTET_STREAM;

            ByteArrayResource resource = new ByteArrayResource(bytes) {
                @Override
                public String getFilename() {
                    return originalFilename;
                }
            };
            HttpHeaders fileHeaders = new HttpHeaders();
            fileHeaders.setContentType(mediaType);
            form.add(fieldName, new HttpEntity<>(resource, fileHeaders));
        } catch (IOException ex) {
            throw new AiServiceException(HttpStatus.BAD_REQUEST, "Failed to read uploaded file bytes.");
        }
    }

    @SuppressWarnings("unchecked")
    public Map<String, Object> checkHealth() {
        try {
            Map<String, Object> result = restClient.get()
                    .uri("/api/ai/health")
                    .retrieve()
                    .body(Map.class);
            return result != null ? result : Map.of("status", "UNKNOWN");
        } catch (Exception ex) {
            return Map.of("status", "DOWN", "ollamaReachable", false, "modelAvailable", false);
        }
    }

    private String extractDetailMessage(String body) {
        if (body == null || body.isBlank()) {
            return null;
        }
        try {
            JsonNode root = objectMapper.readTree(body);
            if (root.has("detail")) {
                return root.get("detail").asText();
            }
            if (root.has("message")) {
                return root.get("message").asText();
            }
        } catch (Exception ignored) {
            // Fall back to raw text if non-JSON
        }
        return body;
    }
}
