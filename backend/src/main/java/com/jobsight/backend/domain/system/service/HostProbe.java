package com.jobsight.backend.domain.system.service;

import com.jobsight.backend.domain.system.dto.response.SystemResponse;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.stream.Stream;

@Slf4j
@Component
public class HostProbe {

    private static final Path PROC = Path.of("/proc");
    private static final Path HOST = Path.of("/host");
    private static final double KB_PER_GB = 1024.0 * 1024;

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
