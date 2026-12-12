-- RUSH — schema SQLite (7 tabele, plan §3)

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS festivals (
    festival_id             TEXT PRIMARY KEY,
    name                    TEXT NOT NULL,
    edition                 TEXT,
    location                TEXT,
    primary_color           TEXT NOT NULL DEFAULT '#FF3CAC',
    secondary_color         TEXT NOT NULL DEFAULT '#F4F4F6',
    font_family             TEXT NOT NULL DEFAULT 'Space Grotesk',
    logo_path               TEXT,
    visual_preset           TEXT NOT NULL DEFAULT 'Stage Contrast',
    tone_of_voice           TEXT,
    mandatory_hashtags_json TEXT NOT NULL DEFAULT '[]',
    watermark_position      TEXT NOT NULL DEFAULT 'bottom-right',
    ai_style_notes          TEXT,
    password_hash           TEXT,
    created_at              TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS festival_members (
    member_id    TEXT PRIMARY KEY,
    festival_id  TEXT NOT NULL REFERENCES festivals(festival_id) ON DELETE CASCADE,
    display_name TEXT NOT NULL,
    role         TEXT NOT NULL CHECK (role IN ('organizer', 'member')),
    token_hash   TEXT NOT NULL UNIQUE,
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS moments (
    moment_id           TEXT PRIMARY KEY,
    festival_id         TEXT NOT NULL REFERENCES festivals(festival_id) ON DELETE CASCADE,
    artist_name         TEXT NOT NULL,
    stage_name          TEXT NOT NULL,
    status              TEXT NOT NULL DEFAULT 'uploading'
                        CHECK (status IN ('uploading', 'analyzing_ai', 'rendering_media', 'ready', 'error')),
    processing_time_sec REAL,
    error_message       TEXT,
    ai_package_json     TEXT,
    rendered_package_json TEXT,
    created_at          TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS assets (
    file_id       TEXT PRIMARY KEY,
    moment_id     TEXT NOT NULL REFERENCES moments(moment_id) ON DELETE CASCADE,
    festival_id   TEXT NOT NULL REFERENCES festivals(festival_id) ON DELETE CASCADE,
    source        TEXT NOT NULL DEFAULT 'desktop',
    media_type    TEXT NOT NULL CHECK (media_type IN ('photo', 'video', 'live')),
    original_path TEXT NOT NULL,
    thumb_path    TEXT,
    proxy_path    TEXT,
    size_bytes    INTEGER,
    duration_sec  REAL,
    width         INTEGER,
    height        INTEGER,
    original_name TEXT,
    contributor_tag TEXT,
    creator_name  TEXT,
    creator_role  TEXT,
    location_label TEXT,
    latitude      REAL,
    longitude     REAL,
    zone_id       TEXT,
    location_source TEXT,
    location_confidence REAL,
    captured_at   TEXT,
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS feed_posts (
    post_id        TEXT PRIMARY KEY,
    festival_id    TEXT NOT NULL REFERENCES festivals(festival_id) ON DELETE CASCADE,
    moment_id      TEXT NOT NULL REFERENCES moments(moment_id) ON DELETE CASCADE,
    format         TEXT NOT NULL CHECK (format IN ('reel', 'carousel')),
    media_url      TEXT NOT NULL,
    cover_url      TEXT,
    headline       TEXT,
    caption        TEXT,
    hashtags_json  TEXT NOT NULL DEFAULT '[]',
    turnaround_sec REAL,
    likes          INTEGER NOT NULL DEFAULT 0,
    created_at     TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS feed_comments (
    comment_id  TEXT PRIMARY KEY,
    post_id     TEXT NOT NULL REFERENCES feed_posts(post_id) ON DELETE CASCADE,
    author      TEXT NOT NULL,
    festival_tag TEXT,
    text        TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS chat_channels (
    channel_id  TEXT PRIMARY KEY,
    scope       TEXT NOT NULL CHECK (scope IN ('festival', 'inter')),
    festival_id TEXT REFERENCES festivals(festival_id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    topic       TEXT
);

CREATE TABLE IF NOT EXISTS chat_messages (
    message_id       TEXT PRIMARY KEY,
    channel_id       TEXT NOT NULL REFERENCES chat_channels(channel_id) ON DELETE CASCADE,
    author           TEXT NOT NULL,
    role_or_festival TEXT,
    accent_color     TEXT,
    text             TEXT NOT NULL,
    attachment_label TEXT,
    created_at       TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_moments_festival ON moments(festival_id);
CREATE INDEX IF NOT EXISTS idx_moments_status ON moments(status);
CREATE INDEX IF NOT EXISTS idx_assets_moment ON assets(moment_id);
CREATE INDEX IF NOT EXISTS idx_assets_festival ON assets(festival_id);
CREATE INDEX IF NOT EXISTS idx_feed_festival ON feed_posts(festival_id);
CREATE INDEX IF NOT EXISTS idx_feed_moment ON feed_posts(moment_id);
CREATE INDEX IF NOT EXISTS idx_comments_post ON feed_comments(post_id);
CREATE INDEX IF NOT EXISTS idx_channels_festival ON chat_channels(festival_id);
CREATE INDEX IF NOT EXISTS idx_messages_channel ON chat_messages(channel_id);
CREATE INDEX IF NOT EXISTS idx_members_festival ON festival_members(festival_id);
CREATE INDEX IF NOT EXISTS idx_members_token ON festival_members(token_hash);
