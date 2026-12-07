package com.jobsight.backend.domain.system.dto.response;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import lombok.Data;

import java.util.List;

// go2rtc 는 consumers·SDP 까지 한 채널에 2KB 넘게 준다. 우리가 보는 것만 받는다
@JsonIgnoreProperties(ignoreUnknown = true)
@Data
public class StreamStateResponse {

    // 송출이 하나라도 붙어 있으면 그 채널은 살아 있다. 안에 든 값은 쓰지 않아 모양을 받지 않는다
    private List<Object> producers = List.of();

    public boolean live() {
        return !producers.isEmpty();
    }
}
