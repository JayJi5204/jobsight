package com.jobsight.backend.domain.system.controller;

import com.jobsight.backend.domain.system.dto.response.SystemResponse;
import com.jobsight.backend.domain.system.service.SystemService;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequiredArgsConstructor
@RequestMapping("/api/system")
public class SystemController {

    private final SystemService systemService;

    @GetMapping
    public SystemResponse systemInfo() {
        return systemService.systemInfo();
    }
}