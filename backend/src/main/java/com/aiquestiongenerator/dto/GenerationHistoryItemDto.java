package com.aiquestiongenerator.dto;

import java.time.Instant;

public record GenerationHistoryItemDto(
        Long id,
        String inputType,
        String topic,
        int questionCount,
        String difficulty,
        String questionFormat,
        String sourceFilename,
        Instant createdAt
) {
}
