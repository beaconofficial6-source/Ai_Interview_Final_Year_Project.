package com.aiquestiongenerator.dto;

public record HealthResponseDto(
        String status,
        String backendService,
        String aiServiceStatus,
        String aiModel,
        boolean aiModelReady,
        boolean tavilyConfigured,
        int maxFileSizeMb
) {
}
