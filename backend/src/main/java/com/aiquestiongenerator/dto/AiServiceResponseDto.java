package com.aiquestiongenerator.dto;

import java.util.List;

public record AiServiceResponseDto(
        String detectedTopic,
        String summary,
        List<QuestionItemDto> questions,
        Boolean ragUsed,
        List<RagSourceDto> sources
) {
}
