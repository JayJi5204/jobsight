package com.jobsight.backend.domain.camera.service;

import com.jobsight.backend.domain.camera.dto.request.DetectionAreaRequest;
import com.jobsight.backend.domain.camera.dto.response.CameraResponse;
import com.jobsight.backend.domain.camera.dto.response.DetectionAreaResponse;
import com.jobsight.backend.domain.camera.entity.CameraEntity;
import com.jobsight.backend.domain.camera.repository.CameraRepository;
import com.jobsight.backend.global.exception.BusinessException;
import com.jobsight.backend.global.exception.ErrorCode;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.data.domain.Sort;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

@Slf4j
@Service
@RequiredArgsConstructor
public class CameraServiceImpl implements CameraService {

    // 다각형이 되는 가장 적은 꼭짓점 수
    private static final int LEAST_VERTICES = 3;

    private static final int POINT_SIZE = 2;

    private final CameraRepository repository;

    @Override
    @Transactional(readOnly = true)
    public List<CameraResponse> cameraList() {
        return repository.findAll(Sort.by("id")).stream()
                .map(CameraResponse::from)
                .toList();
    }

    // 탐지 쪽이 한 번에 받아 간다. 카메라마다 물으면 스무 번을 부르게 된다
    @Override
    @Transactional(readOnly = true)
    public Map<String, DetectionAreaResponse> areaList() {

        Map<String, DetectionAreaResponse> areas = new LinkedHashMap<>();

        for (CameraEntity camera : repository.findAll(Sort.by("id"))) {
            areas.put(camera.getStreamKey(), DetectionAreaResponse.from(camera.getDetectionArea()));
        }

        return areas;
    }

    @Override
    @Transactional(readOnly = true)
    public DetectionAreaResponse area(String streamKey) {
        return DetectionAreaResponse.from(camera(streamKey).getDetectionArea());
    }

    @Override
    @Transactional
    public DetectionAreaResponse changeArea(String streamKey, DetectionAreaRequest request) {

        check(request.getIntrusion(), "침입");
        check(request.getLoiter(), "배회");

        CameraEntity camera = camera(streamKey);
        camera.changeDetectionArea(request.toDetectionArea());

        log.info("{} 탐지 영역을 바꿨습니다 - 침입 {} 점, 배회 {} 점", streamKey,
                camera.getDetectionArea().getIntrusion().size(), camera.getDetectionArea().getLoiter().size());

        return DetectionAreaResponse.from(camera.getDetectionArea());
    }

    private CameraEntity camera(String streamKey) {
        return repository.findByStreamKey(streamKey)
                .orElseThrow(() -> new BusinessException(ErrorCode.CAMERA_NOT_FOUND, streamKey));
    }

    // 빈 영역은 지운 것이다. 그 카메라가 그 종류를 판정하지 않게 되는 것이므로 통과시킨다
    private void check(List<List<Double>> polygon, String name) {

        if (polygon == null || polygon.isEmpty()) {
            return;
        }

        if (polygon.size() < LEAST_VERTICES) {
            throw new BusinessException(ErrorCode.DETECTION_AREA_INVALID, name + " 꼭짓점이 " + polygon.size() + "개입니다");
        }

        for (List<Double> point : polygon) {
            if (point == null || point.size() != POINT_SIZE) {
                throw new BusinessException(ErrorCode.DETECTION_AREA_INVALID, name + " 꼭짓점은 좌표 둘이어야 합니다");
            }
            for (Double value : point) {
                if (value == null || value < 0 || value > 1) {
                    throw new BusinessException(ErrorCode.DETECTION_AREA_INVALID, name + " 좌표는 0~1 이어야 합니다 - " + value);
                }
            }
        }
    }
}
