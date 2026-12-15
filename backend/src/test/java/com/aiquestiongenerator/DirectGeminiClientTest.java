package com.aiquestiongenerator;

import com.aiquestiongenerator.config.AppProperties;
import com.aiquestiongenerator.dto.AiServiceResponseDto;
import com.aiquestiongenerator.service.DirectGeminiClient;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.Test;
import org.springframework.http.MediaType;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.web.client.RestClient;

import java.nio.charset.StandardCharsets;

import static org.junit.jupiter.api.Assertions.*;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.*;
import static org.springframework.test.web.client.response.MockRestResponseCreators.*;

class DirectGeminiClientTest {

    @Test
    void parsesGeminiResponseAndSupportsTextDocument() {
        AppProperties props = new AppProperties();
        props.getGemini().setApiKey("demo-key");
        props.getGemini().setModel("gemini-3.5-flash-lite");

        RestClient.Builder builder = RestClient.builder()
                .baseUrl("https://generativelanguage.googleapis.com");
        MockRestServiceServer server = MockRestServiceServer.bindTo(builder).build();

        String geminiJson = """
                {
                  "candidates": [
                    {
                      "content": {
                        "parts": [
                          {
                            "text": "{\\"detectedTopic\\":\\"Operating Systems\\",\\"summary\\":\\"Deadlock and scheduling.\\",\\"questions\\":[{\\"questionNumber\\":1,\\"questionText\\":\\"Which condition is NOT necessary for deadlock?\\",\\"questionType\\":\\"MCQ\\",\\"options\\":[\\"Mutual Exclusion\\",\\"Hold and Wait\\",\\"Preemption\\",\\"Circular Wait\\"],\\"correctAnswer\\":\\"Preemption\\",\\"explanation\\":\\"Deadlock requires No Preemption, not Preemption.\\"}]}"
                          }
                        ]
                      }
                    }
                  ]
                }
                """;

        server.expect(requestTo("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent"))
                .andExpect(header("x-goog-api-key", "demo-key"))
                .andRespond(withSuccess(geminiJson, MediaType.APPLICATION_JSON));

        DirectGeminiClient client = new DirectGeminiClient(builder.build(), props, new ObjectMapper());
        MockMultipartFile txtFile = new MockMultipartFile(
                "file", "os.txt", "text/plain", "Coffman conditions".getBytes(StandardCharsets.UTF_8)
        );

        AiServiceResponseDto result = client.generateQuestions(
                "System prompt", "User prompt", 1, txtFile
        );

        server.verify();
        assertEquals("Operating Systems", result.detectedTopic());
        assertEquals(1, result.questions().size());
        assertEquals("Preemption", result.questions().get(0).correctAnswer());
    }
}
