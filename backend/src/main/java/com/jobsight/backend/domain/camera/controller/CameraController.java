package com.jobsight.backend.domain.camera.controller;

import com.jobsight.backend.domain.camera.dto.request.DetectionAreaRequest;
import com.jobsight.backend.domain.camera.dto.response.CameraResponse;
import com.jobsight.backend.domain.camera.dto.response.DetectionAreaResponse;
import com.jobsight.backend.domain.camera.service.CameraService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;
import java.util.Map;

@RestController
@RequiredArgsConstructor
@RequestMapping("/api/cameras")
public class CameraController {

    private final CameraService service;

    @GetMapping
    public List<CameraResponse> cameraList(){
        return service.cameraList();
    }

    // 탐지가 켜질 때 한 번에 받아 간다. 카메라 이름을 열쇠로 묶어 준다
    @GetMapping("/areas")
    public Map<String, DetectionAreaResponse> areaList() {
        return service.areaList();
    }

    @GetMapping("/{streamKey}/area")
    public DetectionAreaResponse area(@PathVariable String streamKey) {
        return service.area(streamKey);
    }

    @PutMapping("/{streamKey}/area")
    public DetectionAreaResponse changeArea(@PathVariable String streamKey, @Valid @RequestBody DetectionAreaRequest request) {
        return service.changeArea(streamKey, request);
    }
}
