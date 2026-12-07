package com.jobsight.backend.system;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.jobsight.backend.domain.system.dto.response.StreamStateResponse;
import org.junit.jupiter.api.Test;

import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;

class StreamStateResponseTest {

    // go2rtc /api/streams 가 실제로 주는 모양. consumers 와 안 쓰는 칸들을 그대로 뒀다
    private static final String GO2RTC = """
            {
              "CAM-001": {
                "producers": [
                  {"id": 6, "format_name": "rtsp", "protocol": "rtsp+tcp",
                   "bytes_recv": 2117577570, "medias": ["video, recvonly, H264"]}
                ],
                "consumers": [{"id": 5, "remote_addr": "172.19.0.6:60238"}]
              },
              "CAM-002": {
                "consumers": [{"id": 9}]
              }
            }
            """;

    private final ObjectMapper mapper = new ObjectMapper();

    @Test
    void 안_쓰는_칸이_있어도_읽는다() throws Exception {
        Map<String, StreamStateResponse> streams = read();

        assertThat(streams).containsOnlyKeys("CAM-001", "CAM-002");
    }

    @Test
    void 송출이_붙은_채널만_감시_중이다() throws Exception {
        Map<String, StreamStateResponse> streams = read();

        assertThat(streams.get("CAM-001").live()).isTrue();
        assertThat(streams.get("CAM-002").live()).isFalse();
        assertThat(streams.values().stream().filter(StreamStateResponse::live).count()).isEqualTo(1);
    }

    private Map<String, StreamStateResponse> read() throws Exception {
        return mapper.readValue(GO2RTC, new TypeReference<>() {
        });
    }
}
