ALTER TABLE cameras
    ADD COLUMN detection_area JSONB NOT NULL DEFAULT '{}'::jsonb;
