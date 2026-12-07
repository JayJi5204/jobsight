package com.jobsight.backend.domain.camera.service;

import com.jobsight.backend.domain.camera.dto.request.DetectionAreaRequest;
import com.jobsight.backend.domain.camera.dto.response.CameraResponse;
import com.jobsight.backend.domain.camera.dto.response.DetectionAreaResponse;

import java.util.List;
import java.util.Map;

public interface CameraService {

    List<CameraResponse> cameraList();

    Map<String, DetectionAreaResponse> areaList();

    DetectionAreaResponse area(String streamKey);

    DetectionAreaResponse changeArea(String streamKey, DetectionAreaRequest request);

}
