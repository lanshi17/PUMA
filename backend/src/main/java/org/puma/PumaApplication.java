package org.puma;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.context.properties.ConfigurationPropertiesScan;

@SpringBootApplication
@ConfigurationPropertiesScan
public class PumaApplication {
    public static void main(String[] args) {
        SpringApplication.run(PumaApplication.class, args);
    }
}
