package com.jobsight.backend.domain.camera.dto.request;

import com.jobsight.backend.domain.camera.entity.DetectionArea;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.util.List;

// 모양 규칙은 어노테이션으로 적지 않는다. 꼭짓점이 셋은 되고 좌표가 0~1 이어야 한다는
// 조건이 겹쳐 있어서, 어디가 틀렸는지 말해 주려면 서비스에서 보는 쪽이 낫다
@Data
@NoArgsConstructor
public class DetectionAreaRequest {

    private List<List<Double>> intrusion;

    private List<List<Double>> loiter;

    public DetectionArea toDetectionArea() {
        return new DetectionArea(intrusion, loiter);
    }
}
