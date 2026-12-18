package com.aiquestiongenerator.controller;

import com.aiquestiongenerator.dto.GenerationHistoryItemDto;
import com.aiquestiongenerator.dto.GenerationResponseDto;
import com.aiquestiongenerator.dto.HealthResponseDto;
import com.aiquestiongenerator.service.QuestionGenerationService;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;

import java.util.List;

@RestController
@RequestMapping("/api")
public class QuestionController {

    private final QuestionGenerationService service;

    public QuestionController(QuestionGenerationService service) {
        this.service = service;
    }

    @GetMapping("/health")
    public ResponseEntity<HealthResponseDto> health() {
        return ResponseEntity.ok(service.getSystemHealth());
    }

    @PostMapping(value = "/questions/generate", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ResponseEntity<GenerationResponseDto> generateQuestions(
            @RequestParam(value = "inputType", required = false) String inputType,
            @RequestParam(value = "topic", required = false) String topic,
            @RequestParam(value = "questionCount", defaultValue = "5") int questionCount,
            @RequestParam(value = "difficulty", defaultValue = "MEDIUM") String difficulty,
            @RequestParam(value = "questionFormat", defaultValue = "MIXED") String questionFormat,
            @RequestParam(value = "additionalComment", required = false) String additionalComment,
            @RequestPart(value = "file", required = false) MultipartFile file,
            @RequestPart(value = "image", required = false) MultipartFile image
    ) {
        GenerationResponseDto response = service.generateAndSave(
                inputType,
                topic,
                questionCount,
                difficulty,
                questionFormat,
                additionalComment,
                file,
                image
        );
        return ResponseEntity.ok(response);
    }

    @GetMapping("/questions/history")
    public ResponseEntity<List<GenerationHistoryItemDto>> getHistory() {
        return ResponseEntity.ok(service.getHistory());
    }

    @GetMapping("/questions/{id}")
    public ResponseEntity<GenerationResponseDto> getById(@PathVariable Long id) {
        return ResponseEntity.ok(service.getById(id));
    }

    @DeleteMapping("/questions/{id}")
    public ResponseEntity<Void> deleteById(@PathVariable Long id) {
        service.deleteById(id);
        return ResponseEntity.noContent().build();
    }
}
