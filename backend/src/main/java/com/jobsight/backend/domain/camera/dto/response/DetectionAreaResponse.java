package com.jobsight.backend.domain.camera.dto.response;

import com.jobsight.backend.domain.camera.entity.DetectionArea;
import lombok.Getter;

import java.util.List;

@Getter
public class DetectionAreaResponse {

    private List<List<Double>> intrusion;
    private List<List<Double>> loiter;

    private DetectionAreaResponse() {}

    public static DetectionAreaResponse from(DetectionArea area) {

        DetectionAreaResponse response = new DetectionAreaResponse();

        response.intrusion = area.getIntrusion();
        response.loiter = area.getLoiter();

        return response;
    }
}
