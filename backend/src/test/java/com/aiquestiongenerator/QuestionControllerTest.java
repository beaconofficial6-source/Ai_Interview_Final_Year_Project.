package com.aiquestiongenerator;

import com.aiquestiongenerator.dto.AiServiceResponseDto;
import com.aiquestiongenerator.dto.QuestionItemDto;
import com.aiquestiongenerator.service.AiServiceClient;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;

import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("test")
class QuestionControllerTest {

    @Autowired
    private MockMvc mockMvc;

    @MockitoBean
    private AiServiceClient aiServiceClient;

    @Test
    void generateByTopicAndFetchHistory() throws Exception {
        AiServiceResponseDto mockedAi = new AiServiceResponseDto(
                "Spring Boot",
                "Covers Spring Boot fundamentals.",
                List.of(
                        new QuestionItemDto(
                                1,
                                "What annotation marks a Spring Boot main application class?",
                                "MCQ",
                                List.of("@SpringBootApplication", "@Component", "@Repository", "@Service"),
                                "@SpringBootApplication",
                                "It combines @Configuration, @EnableAutoConfiguration, and @ComponentScan."
                        )
                )
        );

        when(aiServiceClient.checkHealth()).thenReturn(Map.of(
                "status", "UP",
                "model", "qwen2.5:7b",
                "ollamaReachable", true,
                "modelAvailable", true
        ));
        when(aiServiceClient.generateQuestions(anyString(), anyString(), eq(1), eq("TOPIC"), isNull()))
                .thenReturn(mockedAi);

        mockMvc.perform(get("/api/health"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("UP"))
                .andExpect(jsonPath("$.aiModel").value("qwen2.5:7b"))
                .andExpect(jsonPath("$.aiModelReady").value(true));

        mockMvc.perform(multipart("/api/questions/generate")
                        .param("inputType", "TOPIC")
                        .param("topic", "Spring Boot")
                        .param("questionCount", "1")
                        .param("difficulty", "EASY")
                        .param("questionFormat", "MCQ")
                        .param("additionalComment", "Focus on annotations"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.topic").value("Spring Boot"))
                .andExpect(jsonPath("$.questions[0].correctAnswer").value("@SpringBootApplication"));

        mockMvc.perform(get("/api/questions/history"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].topic").value("Spring Boot"));
    }

    @Test
    void rejectOversizedFile() throws Exception {
        byte[] bigBytes = new byte[6 * 1024 * 1024]; // 6 MB > 5 MB limit
        MockMultipartFile bigFile = new MockMultipartFile(
                "file",
                "notes.pdf",
                "application/pdf",
                bigBytes
        );

        mockMvc.perform(multipart("/api/questions/generate")
                        .file(bigFile)
                        .param("inputType", "FILE")
                        .param("questionCount", "3"))
                .andExpect(status().isPayloadTooLarge());
    }

    @Test
    void rejectInvalidImageExtension() throws Exception {
        MockMultipartFile badFile = new MockMultipartFile(
                "file",
                "notes.pdf",
                "application/pdf",
                "dummy".getBytes(StandardCharsets.UTF_8)
        );

        mockMvc.perform(multipart("/api/questions/generate")
                        .file(badFile)
                        .param("inputType", "IMAGE")
                        .param("questionCount", "2"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.message").value("Invalid photo format. Allowed image formats: PNG, JPG, JPEG, WEBP."));
    }
}
