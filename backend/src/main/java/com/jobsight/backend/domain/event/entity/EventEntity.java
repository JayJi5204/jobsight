package com.jobsight.backend.domain.event.entity;

import com.jobsight.backend.domain.event.enumType.EventKind;
import com.jobsight.backend.domain.event.enumType.EventStatus;
import jakarta.persistence.*;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.CreationTimestamp;

import java.time.OffsetDateTime;

@Getter
@Entity
@Table(name = "events")
@NoArgsConstructor
public class EventEntity {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(nullable = false)
    private Long cameraId;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 20)
    private EventKind kind;

    @Column(nullable = false)
    private OffsetDateTime detectedAt;

    private OffsetDateTime endedAt;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 20)
    private EventStatus status;

    private OffsetDateTime ackedAt;

    private String model;

    private Float confidence;

    @CreationTimestamp
    private OffsetDateTime createdAt;

    public EventEntity(Long cameraId, EventKind kind, OffsetDateTime detectedAt, String model, Float confidence) {
        this.cameraId = cameraId;
        this.kind = kind;
        this.detectedAt = detectedAt;
        this.status = EventStatus.OPEN;
        this.model = model;
        this.confidence = confidence;
    }

    // 상황이 끝난 시각만 적는다. status 는 건드리지 않는다 — 사람이 나간 것과
    // 당직자가 확인한 것은 다른 일이다.
    public void clear(OffsetDateTime clearedAt) {
        this.endedAt = clearedAt;
    }

    public void end(OffsetDateTime endedAt) {
        // 탐지가 적어 둔 시각이 있으면 그대로 둔다. 당직자가 한 시간 뒤에 눌러도
        // 상황이 끝난 때까지 그때로 밀리지는 않는다.
        if (this.endedAt == null) {
            this.endedAt = endedAt;
        }

        this.status = EventStatus.ENDED;
    }

    public void ack(OffsetDateTime ackedAt) {
        this.status = EventStatus.ACKED;
        this.ackedAt = ackedAt;
    }

    public void markFalsePositive(OffsetDateTime endedAt) {
        this.status = EventStatus.FALSE_POSITIVE;
        this.endedAt = endedAt;
    }


}
