package com.jobsight.backend.domain.system.dto.response;

import lombok.Data;

@Data
public class SystemResponse {

    private Host host = new Host();
    private Storage storage = new Storage();
    private Recording recording = new Recording();
    private Retention retention = new Retention();
    private Channels channels = new Channels();

    @Data
    public static class Host {
        private String hostname = "";
        private String os = "";
        private Cpu cpu = new Cpu();
        private Memory memory = new Memory();
        private long uptimeS;
    }

    @Data
    public static class Cpu {
        private String model = "";
        private int cores;
        private int usagePct;
    }

    @Data
    public static class Memory {
        private double totalGB;
        private double usedGB;
        private int usagePct;
    }

    @Data
    public static class Storage {
        private String mount = "";
        private double totalGB;
        private double usedGB;
        private double freeGB;
        private int usagePct;
    }

    @Data
    public static class Recording {
        private String dir = "";
        private long files;
        private double sizeGB;
        private Double spanHours;
    }

    @Data
    public static class Retention {
        private int recordDays;
    }

    @Data
    public static class Channels {
        private int total;
        private int watching;
    }
}