package com.aiquestiongenerator.dto;

import java.util.List;

public record QuestionItemDto(
        int questionNumber,
        String questionText,
        String questionType,
        List<String> options,
        String correctAnswer,
        String explanation
) {
}
