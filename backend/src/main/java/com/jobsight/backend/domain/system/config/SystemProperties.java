package com.jobsight.backend.domain.system.config;

import lombok.Data;
import org.springframework.boot.context.properties.ConfigurationProperties;

@Data
@ConfigurationProperties(prefix = "jobsight.system")
public class SystemProperties {
    private String go2rtcUrl;
}
