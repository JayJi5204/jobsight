package com.jobsight.backend.domain.system.service;

import com.jobsight.backend.domain.camera.repository.CameraRepository;
import com.jobsight.backend.domain.recording.config.RecordingProperties;
import com.jobsight.backend.domain.system.config.SystemProperties;
import com.jobsight.backend.domain.system.dto.response.StreamStateResponse;
import com.jobsight.backend.domain.system.dto.response.SystemResponse;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.core.ParameterizedTypeReference;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;
import java.util.stream.Stream;

@Slf4j
@Service
@RequiredArgsConstructor
public class SystemServiceImpl implements SystemService {

    private static final double GB = 1024.0 * 1024 * 1024;
    private static final double HOUR_MS = 3_600_000.0;

    private static final ParameterizedTypeReference<Map<String, StreamStateResponse>> STREAM_MAP =
            new ParameterizedTypeReference<>() {
            };

    private final RecordingProperties recordingProperties;
    private final SystemProperties systemProperties;
    private final CameraRepository cameraRepository;
    private final HostProbe hostProbe;
    private final RestClient restClient = RestClient.create();

    @Override
    public SystemResponse systemInfo() {
        SystemResponse response = new SystemResponse();
        Path root = Path.of(recordingProperties.getRoot());

        fillStorage(response.getStorage(), root);
        fillRecording(response.getRecording(), root);
        response.setHost(hostProbe.read());
        fillChannels(response.getChannels());
        response.getRetention().setRecordDays(recordingProperties.getKeepDays());

        return response;
    }

    private void fillStorage(SystemResponse.Storage storage, Path root) {
        File disk = root.toFile();
        double total = disk.getTotalSpace() / GB;
        // 남은 자리는 usable 로 본다. free 는 root 만 쓸 수 있는 몫까지 세서 실제보다 넉넉하다
        double free = disk.getUsableSpace() / GB;

        storage.setMount(recordingProperties.getDir());
        storage.setTotalGB(round(total));
        storage.setFreeGB(round(free));
        storage.setUsedGB(round(total - free));
        storage.setUsagePct(total > 0 ? (int) Math.round((total - free) / total * 100) : 0);
    }

    private void fillRecording(SystemResponse.Recording recording, Path root) {
        recording.setDir(recordingProperties.getDir());

        try (Stream<Path> walk = Files.walk(root)) {
            long[] count = {0};
            long[] bytes = {0};
            long[] oldest = {Long.MAX_VALUE};

            walk.filter(Files::isRegularFile).forEach(file -> {
                try {
                    count[0]++;
                    bytes[0] += Files.size(file);
                    oldest[0] = Math.min(oldest[0], Files.getLastModifiedTime(file).toMillis());
                } catch (IOException e) {
                    log.debug("녹화 파일을 재지 못했습니다 - {}", file);
                }
            });

            recording.setFiles(count[0]);
            recording.setSizeGB(round(bytes[0] / GB));
            // 가장 오래된 녹화부터 지금까지. 한 개도 없으면 「모름」이다
            recording.setSpanHours(count[0] == 0 ? null : round((System.currentTimeMillis() - oldest[0]) / HOUR_MS));
        } catch (IOException e) {
            log.warn("녹화 폴더를 훑지 못했습니다 - {} {}", root, e.getMessage());
        }
    }

    private void fillChannels(SystemResponse.Channels channels) {
        channels.setTotal((int) cameraRepository.count());
        channels.setWatching(countWatching());
    }

    // go2rtc 가 죽어도 서버 탭은 떠야 한다. 못 세면 0 으로 둔다
    private int countWatching() {
        try {
            Map<String, StreamStateResponse> streams = restClient.get()
                    .uri(systemProperties.getGo2rtcUrl() + "/api/streams")
                    .retrieve()
                    .body(STREAM_MAP);

            if (streams == null) {
                return 0;
            }

            return (int) streams.values().stream().filter(StreamStateResponse::live).count();
        } catch (RestClientException e) {
            log.warn("go2rtc 상태를 받지 못했습니다 - {}", e.getMessage());
            return 0;
        }
    }

    private double round(double value) {
        return Math.round(value * 10) / 10.0;
    }
}
