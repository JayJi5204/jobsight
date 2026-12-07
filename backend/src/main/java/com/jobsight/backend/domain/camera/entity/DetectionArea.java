package com.jobsight.backend.domain.camera.entity;

import lombok.Data;
import lombok.NoArgsConstructor;

import java.util.ArrayList;
import java.util.List;

// 카메라 한 대의 탐지 영역. 침입과 배회는 보통 다른 자리라 따로 둔다
//
// 꼭짓점은 [[x, y], ...] 모양을 그대로 쓴다. 탐지 쪽이 이 모양을 읽으므로 바꾸면 양쪽이 어긋난다
// 좌표는 0~1 비율이다. 픽셀로 두면 해상도나 모델 입력 크기를 손댈 때 영역이 통째로 어긋난다
// 비어 있는 것은 잘못된 것이 아니다 - 그 카메라는 그 종류를 판정하지 않는다는 뜻이다
@Data
@NoArgsConstructor
public class DetectionArea {

    private List<List<Double>> intrusion = new ArrayList<>();

    private List<List<Double>> loiter = new ArrayList<>();

    public DetectionArea(List<List<Double>> intrusion, List<List<Double>> loiter) {
        this.intrusion = intrusion == null ? new ArrayList<>() : intrusion;
        this.loiter = loiter == null ? new ArrayList<>() : loiter;
    }
}
