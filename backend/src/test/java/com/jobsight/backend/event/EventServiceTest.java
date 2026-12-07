package com.jobsight.backend.event;

import com.jobsight.backend.TestcontainersConfiguration;
import com.jobsight.backend.domain.event.dto.request.EventClearRequest;
import com.jobsight.backend.domain.event.dto.request.EventCreateRequest;
import com.jobsight.backend.domain.event.dto.request.EventEndRequest;
import com.jobsight.backend.domain.event.dto.request.EventReviewRequest;
import com.jobsight.backend.domain.event.entity.EventEntity;
import com.jobsight.backend.domain.event.enumType.EventKind;
import com.jobsight.backend.domain.event.enumType.EventStatus;
import com.jobsight.backend.domain.event.repository.EventRepository;
import com.jobsight.backend.domain.event.service.EventService;
import com.jobsight.backend.global.exception.BusinessException;
import com.jobsight.backend.global.exception.ErrorCode;
import lombok.extern.slf4j.Slf4j;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;

import java.time.OffsetDateTime;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.catchThrowableOfType;

@Slf4j
@Import(TestcontainersConfiguration.class)
@SpringBootTest
public class EventServiceTest {

    @Autowired
    EventService service;

    @Autowired
    EventRepository repository;

    private OffsetDateTime now;

    @BeforeEach
    void 비우고_시작한다() {
        repository.deleteAll();
        now = OffsetDateTime.now();
    }

    /** V2 가 심어 둔 CAM-001 로 사건 하나를 만든다 */
    private Long 사건_하나() {
        EventCreateRequest request = new EventCreateRequest();
        request.setStreamKey("CAM-001");
        request.setKind(EventKind.FALL);
        request.setDetectedAt(now.minusMinutes(3));
        request.setModel("yolo");
        request.setConfidence(0.9f);

        return service.create(request).getId();
    }

    @Test
    void 사건은_미확인으로_들어간다() {
        Long id = 사건_하나();

        EventEntity saved = repository.findById(id).orElseThrow();

        log.info("만들어짐 - id = {} status = {} endedAt = {}", saved.getId(), saved.getStatus(), saved.getEndedAt());

        assertThat(saved.getStatus()).isEqualTo(EventStatus.OPEN);
        assertThat(saved.getEndedAt()).isNull();
        assertThat(saved.getAckedAt()).isNull();
    }

    @Test
    void 확인하면_확인한_시각이_남는다() {
        Long id = 사건_하나();

        EventReviewRequest request = new EventReviewRequest();
        request.setStatus(EventStatus.ACKED);
        service.review(id, request);

        EventEntity saved = repository.findById(id).orElseThrow();

        log.info("확인됨 - status = {} ackedAt = {}", saved.getStatus(), saved.getAckedAt());

        assertThat(saved.getStatus()).isEqualTo(EventStatus.ACKED);
        assertThat(saved.getAckedAt()).isNotNull();
    }

    @Test
    void 모르는_카메라면_거절한다() {
        EventCreateRequest request = new EventCreateRequest();
        request.setStreamKey("CAM-999");
        request.setKind(EventKind.FIRE);
        request.setDetectedAt(now);

        BusinessException thrown = catchThrowableOfType(BusinessException.class, () -> service.create(request));

        log.info("거부됨 = {} / {}", thrown.getErrorCode(), thrown.getMessage());

        assertThat(thrown.getErrorCode()).isEqualTo(ErrorCode.CAMERA_NOT_FOUND);
    }

    @Test
    void 끝난_시각이_시작보다_빠르면_거절한다() {
        Long id = 사건_하나();

        EventEndRequest request = new EventEndRequest();
        request.setEndedAt(now.minusHours(1));

        BusinessException thrown = catchThrowableOfType(BusinessException.class, () -> service.end(id, request));

        log.info("거부됨 = {} / {}", thrown.getErrorCode(), thrown.getMessage());

        assertThat(thrown.getErrorCode()).isEqualTo(ErrorCode.EVENT_RANGE_INVALID);
    }

    @Test
    void 확인_취소는_아직_없다() {
        Long id = 사건_하나();

        EventReviewRequest request = new EventReviewRequest();
        request.setStatus(EventStatus.OPEN);

        BusinessException thrown = catchThrowableOfType(BusinessException.class, () -> service.review(id, request));

        log.info("거부됨 = {} / {}", thrown.getErrorCode(), thrown.getMessage());

        assertThat(thrown.getErrorCode()).isEqualTo(ErrorCode.EVENT_REVIEW_UNSUPPORTED);
    }

    @Test
    void 없는_사건이면_거절한다() {
        EventReviewRequest request = new EventReviewRequest();
        request.setStatus(EventStatus.ACKED);

        BusinessException thrown = catchThrowableOfType(BusinessException.class, () -> service.review(9999L, request));

        log.info("거부됨 = {} / {}", thrown.getErrorCode(), thrown.getMessage());

        assertThat(thrown.getErrorCode()).isEqualTo(ErrorCode.EVENT_NOT_FOUND);
    }

    @Test
    void 구간을_닫으면_끝난_시각과_상태가_남는다() {
        Long id = 사건_하나();

        EventEndRequest request = new EventEndRequest();
        request.setEndedAt(now.minusMinutes(1));
        service.end(id, request);

        EventEntity saved = repository.findById(id).orElseThrow();

        log.info("닫힘 - status = {} endedAt = {}", saved.getStatus(), saved.getEndedAt());

        assertThat(saved.getStatus()).isEqualTo(EventStatus.ENDED);
        assertThat(saved.getEndedAt()).isNotNull();
    }

    @Test
    void 오탐으로_처리하면_닫힌다() {
        Long id = 사건_하나();

        EventReviewRequest request = new EventReviewRequest();
        request.setStatus(EventStatus.FALSE_POSITIVE);
        service.review(id, request);

        EventEntity saved = repository.findById(id).orElseThrow();

        log.info("오탐 - status = {} endedAt = {} ackedAt = {}", saved.getStatus(), saved.getEndedAt(), saved.getAckedAt());

        assertThat(saved.getStatus()).isEqualTo(EventStatus.FALSE_POSITIVE);
        assertThat(saved.getEndedAt()).isNotNull();
        assertThat(saved.getAckedAt()).isNull();
    }

    private EventClearRequest 비었다는_말(EventKind kind, OffsetDateTime clearedAt) {
        EventClearRequest request = new EventClearRequest();
        request.setStreamKey("CAM-001");
        request.setKind(kind);
        request.setClearedAt(clearedAt);

        return request;
    }

    @Test
    void 영역이_비면_안_끝난_사건이_닫힌다() {
        Long id = 사건_하나();

        service.clear(비었다는_말(EventKind.FALL, now));

        EventEntity saved = repository.findById(id).orElseThrow();

        log.info("비움 - status = {} endedAt = {}", saved.getStatus(), saved.getEndedAt());

        assertThat(saved.getEndedAt()).isNotNull();
        assertThat(saved.getStatus()).isEqualTo(EventStatus.OPEN);
    }

    @Test
    void 다른_종류는_건드리지_않는다() {
        Long id = 사건_하나();

        service.clear(비었다는_말(EventKind.INTRUSION, now));

        assertThat(repository.findById(id).orElseThrow().getEndedAt()).isNull();
    }

    @Test
    void 이미_끝난_사건은_다시_닫지_않는다() {
        Long id = 사건_하나();

        service.clear(비었다는_말(EventKind.FALL, now.minusMinutes(1)));

        OffsetDateTime first = repository.findById(id).orElseThrow().getEndedAt();

        service.clear(비었다는_말(EventKind.FALL, now));

        assertThat(repository.findById(id).orElseThrow().getEndedAt()).isEqualTo(first);
    }

    @Test
    void 난_때보다_이른_시각은_적지_않는다() {
        Long id = 사건_하나();

        service.clear(비었다는_말(EventKind.FALL, now.minusMinutes(10)));

        EventEntity saved = repository.findById(id).orElseThrow();

        log.info("이른 시각 - detectedAt = {} endedAt = {}", saved.getDetectedAt(), saved.getEndedAt());

        assertThat(saved.getEndedAt()).isEqualTo(saved.getDetectedAt());
    }

    @Test
    void 종료는_탐지가_적어_둔_시각을_덮지_않는다() {
        Long id = 사건_하나();

        service.clear(비었다는_말(EventKind.FALL, now.minusMinutes(1)));

        OffsetDateTime cleared = repository.findById(id).orElseThrow().getEndedAt();

        EventEndRequest request = new EventEndRequest();
        request.setEndedAt(now);
        service.end(id, request);

        EventEntity saved = repository.findById(id).orElseThrow();

        log.info("종료 - status = {} endedAt = {}", saved.getStatus(), saved.getEndedAt());

        assertThat(saved.getStatus()).isEqualTo(EventStatus.ENDED);
        assertThat(saved.getEndedAt()).isEqualTo(cleared);
    }

    @Test
    void 모르는_카메라가_비었다고_하면_거절한다() {
        EventClearRequest request = 비었다는_말(EventKind.FALL, now);
        request.setStreamKey("CAM-없음");

        BusinessException thrown = catchThrowableOfType(BusinessException.class, () -> service.clear(request));

        log.info("거부됨 = {} / {}", thrown.getErrorCode(), thrown.getMessage());

        assertThat(thrown.getErrorCode()).isEqualTo(ErrorCode.CAMERA_NOT_FOUND);
    }
}
