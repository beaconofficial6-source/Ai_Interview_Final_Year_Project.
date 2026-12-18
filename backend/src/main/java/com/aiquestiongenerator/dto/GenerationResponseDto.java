package com.aiquestiongenerator.dto;

import java.time.Instant;
import java.util.List;

public record GenerationResponseDto(
        Long id,
        String inputType,
        String topic,
        String additionalComment,
        int questionCount,
        String difficulty,
        String questionFormat,
        String sourceFilename,
        Long sourceFileSizeBytes,
        String summary,
        boolean ragUsed,
        List<RagSourceDto> sources,
        Instant createdAt,
        List<QuestionItemDto> questions
) {
}
