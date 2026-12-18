package com.aiquestiongenerator;

import com.aiquestiongenerator.dto.AiServiceResponseDto;
import com.aiquestiongenerator.dto.QuestionItemDto;
import com.aiquestiongenerator.dto.RagSourceDto;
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
    void generateByTopicDoesNotExposeSystemPromptAndFetchesHistory() throws Exception {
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
                ),
                true,
                List.of(new RagSourceDto("Spring Boot Docs", "https://spring.io", "tavily_web"))
        );

        when(aiServiceClient.checkHealth()).thenReturn(Map.of(
                "status", "UP",
                "model", "qwen2.5:7b",
                "ollamaReachable", true,
                "modelAvailable", true,
                "tavilyConfigured", false
        ));
        when(aiServiceClient.generateQuestions(anyString(), anyString(), eq(1), eq("TOPIC"), isNull(), isNull()))
                .thenReturn(mockedAi);

        mockMvc.perform(get("/api/health"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("UP"))
                .andExpect(jsonPath("$.aiModel").value("qwen2.5:7b"))
                .andExpect(jsonPath("$.aiModelReady").value(true))
                .andExpect(jsonPath("$.tavilyConfigured").value(false));

        mockMvc.perform(multipart("/api/questions/generate")
                        .param("inputType", "TOPIC")
                        .param("topic", "Spring Boot")
                        .param("questionCount", "1")
                        .param("difficulty", "EASY")
                        .param("questionFormat", "MCQ")
                        .param("additionalComment", "Focus on annotations"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.topic").value("Spring Boot"))
                .andExpect(jsonPath("$.ragUsed").value(true))
                .andExpect(jsonPath("$.sources[0].title").value("Spring Boot Docs"))
                .andExpect(jsonPath("$.systemPromptUsed").doesNotExist())
                .andExpect(jsonPath("$.questions[0].correctAnswer").value("@SpringBootApplication"));

        mockMvc.perform(get("/api/questions/history"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].topic").value("Spring Boot"));
    }

    @Test
    void generateWithUploadedPdfFile() throws Exception {
        AiServiceResponseDto mockedAi = new AiServiceResponseDto(
                "Transformer Research Paper",
                "Covers attention mechanism and publication date.",
                List.of(
                        new QuestionItemDto(
                                1,
                                "When was the paper published?",
                                "SHORT_ANSWER",
                                List.of(),
                                "2017",
                                "Published in June 2017."
                        )
                ),
                true,
                List.of(new RagSourceDto("paper.pdf", "", "document"))
        );

        when(aiServiceClient.generateQuestions(anyString(), anyString(), eq(1), eq("FILE"), notNull(), isNull()))
                .thenReturn(mockedAi);

        MockMultipartFile pdfFile = new MockMultipartFile(
                "file", "paper.pdf", "application/pdf", "%PDF-1.4 dummy".getBytes(StandardCharsets.UTF_8)
        );

        mockMvc.perform(multipart("/api/questions/generate")
                        .file(pdfFile)
                        .param("topic", "Transformer Research Paper")
                        .param("questionCount", "1"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.inputType").value("FILE"))
                .andExpect(jsonPath("$.sourceFilename").value("paper.pdf"))
                .andExpect(jsonPath("$.systemPromptUsed").doesNotExist());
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
                "image",
                "notes.pdf",
                "application/pdf",
                "dummy".getBytes(StandardCharsets.UTF_8)
        );

        mockMvc.perform(multipart("/api/questions/generate")
                        .file(badFile)
                        .param("questionCount", "2"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.message").value("Invalid photo format. Allowed image formats: PNG, JPG, JPEG, WEBP."));
    }
}
