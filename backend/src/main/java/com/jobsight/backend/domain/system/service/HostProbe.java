package com.jobsight.backend.domain.system.service;

import com.jobsight.backend.domain.system.dto.response.SystemResponse;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.stream.Stream;

/**
 * 리눅스 호스트를 읽는다. jobsight 가 무엇인지는 모른다 — `/proc` 과 `/host` 의 파일 형식만 안다.
 *
 * 컨테이너 안이지만 `/proc` 은 도커가 가리지 않아 **호스트 값이 그대로** 보인다.
 * 반대로 호스트 이름 · 배포판 · 보드 이름은 컨테이너 것이 보이므로, compose 가 붙여 준
 * `/host` 아래 파일에서 읽는다. 그 마운트가 없는 기계에서는 빈 값으로 둔다.
 */
@Slf4j
@Component
public class HostProbe {

    private static final Path PROC = Path.of("/proc");
    private static final Path HOST = Path.of("/host");
    private static final double KB_PER_GB = 1024.0 * 1024;

    /** 직전에 읽은 /proc/stat 누적값과 그때 계산한 사용률 */
    private long[] lastCpu;
    private int lastPct;

    public SystemResponse.Host read() {
        SystemResponse.Host host = new SystemResponse.Host();

        host.setHostname(readHostFile("hostname"));
        host.setOs(readOsName());
        host.setUptimeS(readUptimeS());

        host.getCpu().setModel(readHostFile("board"));
        host.getCpu().setCores(readCores());
        host.getCpu().setUsagePct(readCpuUsagePct());

        fillMemory(host.getMemory());

        return host;
    }

    /** 호스트 파일 한 줄. 없으면 빈 문자열이다 — 보드 이름은 ARM 보드에만 있어 없는 기계가 정상이다 */
    private String readHostFile(String name) {
        try {
            return Files.readString(HOST.resolve(name)).replace("\0", "").trim();
        } catch (IOException e) {
            log.debug("호스트 파일이 없습니다 - {}", name);
            return "";
        }
    }

    private String readOsName() {
        try {
            return Files.readAllLines(HOST.resolve("os-release")).stream()
                    .filter(line -> line.startsWith("PRETTY_NAME="))
                    .findFirst()
                    .map(line -> line.substring("PRETTY_NAME=".length()).replace("\"", "").trim())
                    .orElse("");
        } catch (IOException e) {
            log.debug("os-release 를 읽지 못했습니다");
            return "";
        }
    }

    private long readUptimeS() {
        try {
            return (long) Double.parseDouble(Files.readString(PROC.resolve("uptime")).trim().split("\\s+")[0]);
        } catch (IOException | RuntimeException e) {
            log.debug("/proc/uptime 을 읽지 못했습니다");
            return 0;
        }
    }

    private int readCores() {
        try (Stream<String> lines = Files.lines(PROC.resolve("cpuinfo"))) {
            return (int) lines.filter(line -> line.startsWith("processor")).count();
        } catch (IOException e) {
            log.debug("/proc/cpuinfo 를 읽지 못했습니다");
            return 0;
        }
    }

    /** MemFree 가 아니라 MemAvailable 을 쓴다. 리눅스는 남는 메모리를 캐시로 쓰므로 MemFree 는 늘 작다 */
    private void fillMemory(SystemResponse.Memory memory) {
        long total = readMeminfoKb("MemTotal");
        long available = readMeminfoKb("MemAvailable");
        if (total <= 0) {
            return;
        }

        long used = total - available;
        memory.setTotalGB(round(total / KB_PER_GB));
        memory.setUsedGB(round(used / KB_PER_GB));
        memory.setUsagePct((int) Math.round(used * 100.0 / total));
    }

    private long readMeminfoKb(String key) {
        try (Stream<String> lines = Files.lines(PROC.resolve("meminfo"))) {
            return lines.filter(line -> line.startsWith(key + ":"))
                    .findFirst()
                    .map(line -> Long.parseLong(line.replaceAll("\\D+", "")))
                    .orElse(0L);
        } catch (IOException | RuntimeException e) {
            log.debug("/proc/meminfo 에서 {} 를 읽지 못했습니다", key);
            return 0L;
        }
    }

    /**
     * `/proc/stat` 은 부팅 이후 **누적**이라 한 번 읽어서는 사용률을 모른다. 직전 값과의 차분을 쓴다.
     *
     * 그래서 **첫 호출은 0** 이다 — 견줄 것이 없다. 화면이 30초마다 다시 묻기 때문에
     * 두 번째부터는 그 30초의 평균이 나온다.
     *
     * 화면이 둘 이상 열려 있으면 요청이 겹칠 수 있다. 그때 잴 틈이 없으면 **직전 값을 그대로**
     * 돌려준다 — 0 으로 떨어뜨리면 숫자가 깜빡인다. 기준점도 그대로 둬서 다음 바퀴가 짧아지지 않게 한다.
     */
    private synchronized int readCpuUsagePct() {
        long[] now = readCpuTimes();
        if (now == null) {
            return lastPct;
        }

        long[] before = lastCpu;
        if (before == null) {
            lastCpu = now;
            return 0;
        }

        long total = now[0] - before[0];
        if (total <= 0) {
            return lastPct;
        }

        lastCpu = now;
        lastPct = (int) Math.round((total - (now[1] - before[1])) * 100.0 / total);

        return lastPct;
    }

    /** {전체, 쉰 시간}. 쉰 것은 idle 과 iowait 를 합한다 */
    private long[] readCpuTimes() {
        try (Stream<String> lines = Files.lines(PROC.resolve("stat"))) {
            String[] parts = lines.filter(line -> line.startsWith("cpu "))
                    .findFirst()
                    .map(line -> line.trim().split("\\s+"))
                    .orElse(null);
            if (parts == null) {
                return null;
            }

            long total = 0;
            for (int i = 1; i < parts.length; i++) {
                total += Long.parseLong(parts[i]);
            }
            return new long[]{total, Long.parseLong(parts[4]) + Long.parseLong(parts[5])};
        } catch (IOException | RuntimeException e) {
            log.debug("/proc/stat 을 읽지 못했습니다");
            return null;
        }
    }

    private double round(double value) {
        return Math.round(value * 10) / 10.0;
    }
}
