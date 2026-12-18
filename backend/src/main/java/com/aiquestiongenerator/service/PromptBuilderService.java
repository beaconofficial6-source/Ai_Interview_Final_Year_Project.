package com.aiquestiongenerator.service;

import org.springframework.stereotype.Service;

@Service
public class PromptBuilderService {

    public String buildSystemPrompt(
            String inputType,
            int questionCount,
            String difficulty,
            String questionFormat
    ) {
        String sourceInstruction = switch (inputType) {
            case "FILE" -> "Carefully analyze the attached document/research paper and generate questions grounded strictly in its facts, dates, methodology, numbers, and conclusions.";
            case "IMAGE" -> "Carefully inspect the attached photo/image (text, diagrams, charts, equations, or visual content) and generate questions based directly on it.";
            case "COMBINED" -> "Carefully analyze BOTH the attached document/research paper and the attached image/diagram together, grounding all questions in their exact facts, dates, numbers, and visual details.";
            default -> "Generate accurate, educational, and well-structured questions on the requested topic.";
        };

        return """
                You are an expert educator, curriculum designer, and assessment author.
                %s

                Requirements:
                1. Generate EXACTLY %d question(s).
                2. Target difficulty level: %s.
                3. Question format preference: %s (valid questionType values: MCQ, SHORT_ANSWER, TRUE_FALSE).
                4. For MCQ questions, always provide 4 clear, distinct options in the options array WITHOUT letter/number prefixes (no "A)", "a.", "1)"), and set correctAnswer to the EXACT full text of the matching option.
                5. For TRUE_FALSE questions, provide options ["True", "False"] and set correctAnswer to "True" or "False".
                6. For SHORT_ANSWER questions, leave options as an empty array [] and provide a concise, accurate correctAnswer.
                7. Always preserve exact dates, years, metrics, authors, and factual data from the source material without guessing or inventing facts.
                8. Always provide a non-empty, helpful explanation for every question.
                9. Always return a concise detectedTopic and a non-empty 1-2 sentence summary.
                """.formatted(sourceInstruction, questionCount, difficulty, questionFormat).trim();
    }

    public String buildUserPrompt(
            String inputType,
            String topic,
            int questionCount,
            String difficulty,
            String questionFormat,
            String additionalComment,
            String documentFilename,
            String imageFilename
    ) {
        StringBuilder sb = new StringBuilder();
        sb.append("Please generate ").append(questionCount).append(" ").append(difficulty.toLowerCase())
                .append(" question(s) in ").append(questionFormat).append(" format.\n");

        if (topic != null && !topic.isBlank()) {
            sb.append("Topic / Title: ").append(topic.trim()).append("\n");
        } else {
            sb.append("Topic / Title: Infer the primary topic from the attached ")
                    .append(inputType.toLowerCase().replace("_", " ")).append(".\n");
        }

        if (documentFilename != null && !documentFilename.isBlank()) {
            sb.append("Attached document: ").append(documentFilename).append("\n");
        }
        if (imageFilename != null && !imageFilename.isBlank()) {
            sb.append("Attached image: ").append(imageFilename).append("\n");
        }

        if (additionalComment != null && !additionalComment.isBlank()) {
            sb.append("Additional user instructions: ").append(additionalComment.trim()).append("\n");
        }

        return sb.toString().trim();
    }
}
