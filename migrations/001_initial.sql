CREATE SCHEMA IF NOT EXISTS night_watch;
CREATE TABLE IF NOT EXISTS night_watch.schema_version (
    version integer PRIMARY KEY,
    applied_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS night_watch.sessions (
    session_id text PRIMARY KEY,
    state jsonb NOT NULL,
    next_seq numeric NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS night_watch.events (
    session_id text NOT NULL,
    seq numeric NOT NULL,
    payload text NOT NULL,
    event jsonb NOT NULL,
    deadline timestamptz NOT NULL,
    accepted_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    status integer,
    body jsonb,
    PRIMARY KEY (session_id, seq),
    CHECK ((status IS NULL) = (body IS NULL))
);
CREATE INDEX IF NOT EXISTS pending_events ON night_watch.events(session_id,seq) WHERE status IS NULL;
CREATE TABLE IF NOT EXISTS night_watch.compiled_cache (
    key text PRIMARY KEY,
    artifact jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
INSERT INTO night_watch.schema_version(version) VALUES(1) ON CONFLICT DO NOTHING;
