package com.aiquestiongenerator;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.context.properties.ConfigurationPropertiesScan;

@SpringBootApplication
@ConfigurationPropertiesScan
public class AiQuestionGeneratorApplication {

    public static void main(String[] args) {
        SpringApplication.run(AiQuestionGeneratorApplication.class, args);
    }
}
