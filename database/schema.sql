-- =============================================================
--  AI Video Bot — PostgreSQL Schema
--  Runs automatically on first container start via
--  /docker-entrypoint-initdb.d/01_schema.sql
-- =============================================================

-- Enable pgcrypto for gen_random_uuid() (Postgres < 13 compat)
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- =============================================================
--  ENUM TYPES
-- =============================================================

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'job_status') THEN
        CREATE TYPE job_status AS ENUM (
            'queued',
            'fetching',
            'scripting',
            'processing',
            'rendering',
            'uploading',
            'done',
            'failed'
        );
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'scene_status') THEN
        CREATE TYPE scene_status AS ENUM (
            'pending',
            'tts_running',
            'tts_done',
            'image_running',
            'image_done',
            'rendering',
            'done',
            'failed'
        );
    END IF;
END
$$;

-- =============================================================
--  TABLE: topics
-- =============================================================

CREATE TABLE IF NOT EXISTS topics (
    id          SERIAL PRIMARY KEY,
    name        TEXT        NOT NULL,
    language    CHAR(2)     NOT NULL DEFAULT 'vi',   -- 'vi' | 'en'
    category    TEXT,                                 -- e.g. 'history', 'science'
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_used_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_topics_language  ON topics (language);
CREATE INDEX IF NOT EXISTS idx_topics_category  ON topics (category);
CREATE INDEX IF NOT EXISTS idx_topics_last_used ON topics (last_used_at NULLS FIRST);

COMMENT ON TABLE topics IS 'Pool of topics fed to the video-generation pipeline.';

-- =============================================================
--  TABLE: video_jobs
-- =============================================================

CREATE TABLE IF NOT EXISTS video_jobs (
    id              BIGSERIAL   PRIMARY KEY,
    topic_id        INT         REFERENCES topics (id) ON DELETE SET NULL,

    -- Lifecycle
    status          job_status  NOT NULL DEFAULT 'queued',

    -- Wikipedia content
    wiki_title      TEXT,
    wiki_content    TEXT,

    -- AI-generated screenplay stored as JSONB
    script_json     JSONB,

    -- Scene counters
    scenes_total    INT         NOT NULL DEFAULT 0,
    scenes_done     INT         NOT NULL DEFAULT 0,

    -- Error tracking
    error_message   TEXT,
    retry_count     SMALLINT    NOT NULL DEFAULT 0,

    -- Output
    youtube_url     TEXT,

    -- Timestamps
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_jobs_status     ON video_jobs (status);
CREATE INDEX IF NOT EXISTS idx_jobs_topic_id   ON video_jobs (topic_id);
CREATE INDEX IF NOT EXISTS idx_jobs_created_at ON video_jobs (created_at DESC);

COMMENT ON TABLE  video_jobs                IS 'One row per video-generation run.';
COMMENT ON COLUMN video_jobs.script_json    IS 'Full screenplay JSON returned by Claude, including scenes array.';
COMMENT ON COLUMN video_jobs.scenes_total   IS 'Total scenes planned for this job.';
COMMENT ON COLUMN video_jobs.scenes_done    IS 'Scenes whose video clip has been rendered successfully.';

-- Auto-update updated_at on every row change
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_video_jobs_updated_at ON video_jobs;
CREATE TRIGGER trg_video_jobs_updated_at
    BEFORE UPDATE ON video_jobs
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- =============================================================
--  TABLE: scenes
-- =============================================================

CREATE TABLE IF NOT EXISTS scenes (
    id              BIGSERIAL    PRIMARY KEY,
    job_id          BIGINT       NOT NULL REFERENCES video_jobs (id) ON DELETE CASCADE,
    scene_number    SMALLINT     NOT NULL,

    -- Script content
    narration       TEXT,
    image_prompt    TEXT,
    duration        NUMERIC(6,2),   -- seconds, e.g. 7.50

    -- File paths (relative to /media volume root)
    audio_path      TEXT,
    image_path      TEXT,
    video_path      TEXT,

    -- State
    status          scene_status NOT NULL DEFAULT 'pending',

    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    UNIQUE (job_id, scene_number)
);

CREATE INDEX IF NOT EXISTS idx_scenes_job_id ON scenes (job_id);
CREATE INDEX IF NOT EXISTS idx_scenes_status ON scenes (status);

COMMENT ON TABLE  scenes               IS 'Individual scenes belonging to a video_job.';
COMMENT ON COLUMN scenes.duration      IS 'Target duration in seconds derived from TTS audio length.';
COMMENT ON COLUMN scenes.audio_path    IS 'Path relative to /media — e.g. jobs/42/scenes/01_audio.mp3';
COMMENT ON COLUMN scenes.image_path    IS 'Path relative to /media — e.g. jobs/42/scenes/01_image.png';
COMMENT ON COLUMN scenes.video_path    IS 'Path relative to /media — e.g. jobs/42/scenes/01_clip.mp4';
