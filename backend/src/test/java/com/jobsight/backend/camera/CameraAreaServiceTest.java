package com.jobsight.backend.camera;

import com.jobsight.backend.TestcontainersConfiguration;
import com.jobsight.backend.domain.camera.dto.request.DetectionAreaRequest;
import com.jobsight.backend.domain.camera.dto.response.DetectionAreaResponse;
import com.jobsight.backend.domain.camera.service.CameraService;
import com.jobsight.backend.global.exception.BusinessException;
import com.jobsight.backend.global.exception.ErrorCode;
import lombok.extern.slf4j.Slf4j;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;

import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.catchThrowableOfType;

@Slf4j
@Import(TestcontainersConfiguration.class)
@SpringBootTest
public class CameraAreaServiceTest {

    /** V2 가 심어 둔 카메라 */
    private static final String CAM = "CAM-001";

    /** 화면 아래 절반 */
    private static final List<List<Double>> LOWER =
            List.of(List.of(0.0, 0.5), List.of(1.0, 0.5), List.of(1.0, 1.0), List.of(0.0, 1.0));

    /** 화면 오른쪽 절반 */
    private static final List<List<Double>> RIGHT =
            List.of(List.of(0.5, 0.0), List.of(1.0, 0.0), List.of(1.0, 1.0), List.of(0.5, 1.0));

    @Autowired
    CameraService service;

    @BeforeEach
    void 영역을_비우고_시작한다() {
        service.changeArea(CAM, request(null, null));
    }

    private DetectionAreaRequest request(List<List<Double>> intrusion, List<List<Double>> loiter) {

        DetectionAreaRequest request = new DetectionAreaRequest();

        request.setIntrusion(intrusion);
        request.setLoiter(loiter);

        return request;
    }

    // jsonb 로 넣었다 꺼내는 길이 실제로 통하는지 본다. 여기가 막히면 나머지는 의미가 없다
    @Test
    void 영역을_저장하면_그대로_다시_읽힌다() {
        service.changeArea(CAM, request(LOWER, null));

        DetectionAreaResponse saved = service.area(CAM);

        log.info("읽음 - 침입 {}", saved.getIntrusion());

        assertThat(saved.getIntrusion()).isEqualTo(LOWER);
    }

    @Test
    void 침입과_배회를_따로_둔다() {
        service.changeArea(CAM, request(LOWER, RIGHT));

        DetectionAreaResponse saved = service.area(CAM);

        log.info("침입 {} 점, 배회 {} 점", saved.getIntrusion().size(), saved.getLoiter().size());

        assertThat(saved.getIntrusion()).isEqualTo(LOWER);
        assertThat(saved.getLoiter()).isEqualTo(RIGHT);
    }

    // 영역을 지우는 길이다. 그 카메라는 그 종류를 판정하지 않게 된다
    @Test
    void 빈_영역은_지운_것으로_받는다() {
        service.changeArea(CAM, request(LOWER, null));

        DetectionAreaResponse cleared = service.changeArea(CAM, request(List.of(), null));

        assertThat(cleared.getIntrusion()).isEmpty();
        assertThat(service.area(CAM).getIntrusion()).isEmpty();
    }

    @Test
    void 꼭짓점이_셋_미만이면_거부한다() {
        List<List<Double>> line = List.of(List.of(0.1, 0.1), List.of(0.9, 0.9));

        BusinessException thrown =
                catchThrowableOfType(BusinessException.class, () -> service.changeArea(CAM, request(line, null)));

        log.info("거부됨 = {} / {}", thrown.getErrorCode(), thrown.getMessage());

        assertThat(thrown.getErrorCode()).isEqualTo(ErrorCode.DETECTION_AREA_INVALID);
    }

    // 비율이 아니라 픽셀을 보낸 경우가 여기 걸린다
    @Test
    void 좌표가_0에서_1_밖이면_거부한다() {
        List<List<Double>> pixels =
                List.of(List.of(0.0, 540.0), List.of(960.0, 540.0), List.of(960.0, 1080.0));

        BusinessException thrown =
                catchThrowableOfType(BusinessException.class, () -> service.changeArea(CAM, request(pixels, null)));

        log.info("거부됨 = {} / {}", thrown.getErrorCode(), thrown.getMessage());

        assertThat(thrown.getErrorCode()).isEqualTo(ErrorCode.DETECTION_AREA_INVALID);
    }

    @Test
    void 좌표가_둘이_아니면_거부한다() {
        List<List<Double>> three = List.of(List.of(0.1, 0.1, 0.1), List.of(0.9, 0.9), List.of(0.5, 0.2));

        BusinessException thrown =
                catchThrowableOfType(BusinessException.class, () -> service.changeArea(CAM, request(three, null)));

        log.info("거부됨 = {} / {}", thrown.getErrorCode(), thrown.getMessage());

        assertThat(thrown.getErrorCode()).isEqualTo(ErrorCode.DETECTION_AREA_INVALID);
    }

    @Test
    void 모르는_카메라면_거부한다() {
        BusinessException thrown =
                catchThrowableOfType(BusinessException.class, () -> service.area("CAM-없음"));

        log.info("거부됨 = {} / {}", thrown.getErrorCode(), thrown.getMessage());

        assertThat(thrown.getErrorCode()).isEqualTo(ErrorCode.CAMERA_NOT_FOUND);
    }

    // 탐지 쪽이 이 모양을 그대로 읽는다
    @Test
    void 카메라_이름을_열쇠로_묶어_준다() {
        service.changeArea(CAM, request(LOWER, null));

        Map<String, DetectionAreaResponse> areas = service.areaList();

        log.info("카메라 {}대 - {}", areas.size(), areas.keySet());

        assertThat(areas).containsKey(CAM);
        assertThat(areas.get(CAM).getIntrusion()).isEqualTo(LOWER);
    }
}
