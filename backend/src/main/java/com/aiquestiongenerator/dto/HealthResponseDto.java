package com.aiquestiongenerator.dto;

public record HealthResponseDto(
        String status,
        String backendService,
        String aiServiceStatus,
        boolean geminiApiKeyConfigured,
        int maxFileSizeMb
) {
}
