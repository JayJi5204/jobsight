package com.jobsight.backend.domain.camera.entity;

import com.jobsight.backend.domain.camera.enumType.Zone;
import jakarta.persistence.*;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.CreationTimestamp;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

import java.time.OffsetDateTime;

@Getter
@Entity
@Table(name = "cameras")
@NoArgsConstructor
public class CameraEntity {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    private String streamKey;

    private String location;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 20)
    private Zone zone;

    // zone 은 서울 구다. 탐지 영역은 화면 안의 자리라서 이름을 나눠야 한다
    @JdbcTypeCode(SqlTypes.JSON)
    @Column(nullable = false, columnDefinition = "jsonb")
    private DetectionArea detectionArea = new DetectionArea();

    @CreationTimestamp
    private OffsetDateTime createdAt;

    public CameraEntity(String streamKey, String location,Zone zone) {
        this.streamKey = streamKey;
        this.location = location;
        this.zone=zone;
    }

    public void changeDetectionArea(DetectionArea detectionArea) {
        this.detectionArea = detectionArea;
    }

}
