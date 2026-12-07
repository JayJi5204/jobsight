package com.jobsight.backend.domain.event.service;

import com.jobsight.backend.domain.camera.entity.CameraEntity;
import com.jobsight.backend.domain.camera.repository.CameraRepository;
import com.jobsight.backend.domain.event.dto.request.EventClearRequest;
import com.jobsight.backend.domain.event.dto.request.EventCreateRequest;
import com.jobsight.backend.domain.event.dto.request.EventEndRequest;
import com.jobsight.backend.domain.event.dto.request.EventReviewRequest;
import com.jobsight.backend.domain.event.dto.response.EventResponse;
import com.jobsight.backend.domain.event.entity.EventEntity;
import com.jobsight.backend.domain.event.enumType.EventKind;
import com.jobsight.backend.domain.event.enumType.EventStatus;
import com.jobsight.backend.domain.event.repository.EventRepository;
import com.jobsight.backend.global.exception.BusinessException;
import com.jobsight.backend.global.exception.ErrorCode;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.data.domain.PageRequest;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.OffsetDateTime;
import java.util.List;

@Slf4j
@Service
@RequiredArgsConstructor
public class EventServiceImpl implements EventService {

    private static final int MAX_LIMIT = 1000;

    private final EventRepository eventRepository;
    private final CameraRepository cameraRepository;

    @Override
    @Transactional(readOnly = true)
    public List<EventResponse> eventList(OffsetDateTime from, OffsetDateTime to, Long cameraId, EventKind kind, EventStatus status, int limit) {

        PageRequest page = PageRequest.of(0, Math.min(limit, MAX_LIMIT));

        return eventRepository.search(from, to, cameraId, kind, status, page).stream()
                .map(EventResponse::from)
                .toList();
    }

    @Override
    @Transactional
    public EventResponse create(EventCreateRequest request) {

        CameraEntity cameraEntity = camera(request.getStreamKey());

        EventEntity eventEntity = new EventEntity(
                cameraEntity.getId(),
                request.getKind(),
                request.getDetectedAt(),
                request.getModel(),
                request.getConfidence());

        eventRepository.save(eventEntity);

        log.debug("사건 들어옴 - streamKey = {} kind ={}", request.getStreamKey(), request.getKind());

        return EventResponse.from(eventEntity);
    }

    @Override
    @Transactional
    public EventResponse review(Long id, EventReviewRequest request) {

        EventEntity eventEntity = find(id);

        if (request.getStatus() == EventStatus.ACKED) {
            eventEntity.ack(OffsetDateTime.now());
        } else if (request.getStatus() == EventStatus.FALSE_POSITIVE) {
            eventEntity.markFalsePositive(OffsetDateTime.now());
        } else {
            throw new BusinessException(ErrorCode.EVENT_REVIEW_UNSUPPORTED);
        }

        log.debug("사건 확인 - id = {}", id);

        return EventResponse.from(eventEntity);
    }

    @Override
    @Transactional
    public EventResponse end(Long id, EventEndRequest request) {

        EventEntity eventEntity = find(id);

        if (request.getEndedAt().isBefore(eventEntity.getDetectedAt())) {
            throw new BusinessException(ErrorCode.EVENT_RANGE_INVALID);
        }

        eventEntity.end(request.getEndedAt());

        log.debug("구간 닫힘 - id = {} endedAt = {}", id, request.getEndedAt());

        return EventResponse.from(eventEntity);
    }

    // 탐지가 영역이 빈 것을 보고 보낸다. 어느 건인지는 적어 보내지 않는다 — 탐지는
    // 영상이 끊길 때마다 사건 번호를 잃어서, 그 카메라의 그 종류 중 아직 안 끝난 것을
    // 여기서 모두 닫는다. 그래야 번호를 잃은 사이에 쌓인 묵은 사건까지 함께 풀린다.
    @Override
    @Transactional
    public List<EventResponse> clear(EventClearRequest request) {

        CameraEntity cameraEntity = camera(request.getStreamKey());

        List<EventEntity> running = eventRepository.running(cameraEntity.getId(), request.getKind());

        for (EventEntity eventEntity : running) {
            // 난 때보다 이른 시각은 적지 않는다. 다시 붙으면서 보낸 것이 묵은 사건에
            // 닿으면 끝난 때가 난 때보다 빨라진다.
            OffsetDateTime clearedAt = request.getClearedAt().isBefore(eventEntity.getDetectedAt())
                    ? eventEntity.getDetectedAt()
                    : request.getClearedAt();

            eventEntity.clear(clearedAt);
        }

        log.debug("영역이 빔 - streamKey = {} kind = {} 닫은 건 = {}",
                request.getStreamKey(), request.getKind(), running.size());

        return running.stream().map(EventResponse::from).toList();
    }

    private CameraEntity camera(String streamKey) {
        return cameraRepository.findByStreamKey(streamKey)
                .orElseThrow(() -> {
                    log.warn("모르는 카메라로 사건이 들어왔습니다 - streamKey={}", streamKey);
                    return new BusinessException(ErrorCode.CAMERA_NOT_FOUND, streamKey);
                });
    }

    private EventEntity find(Long id) {
        return eventRepository.findById(id)
                .orElseThrow(() -> new BusinessException(ErrorCode.EVENT_NOT_FOUND, String.valueOf(id)));
    }
}
