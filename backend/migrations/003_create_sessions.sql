CREATE TABLE IF NOT EXISTS control_sessions (
    id         UUID PRIMARY KEY,
    robot_id   UUID NOT NULL REFERENCES robots(id) ON DELETE CASCADE,
    admin_id   UUID NOT NULL REFERENCES admins(id) ON DELETE CASCADE,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ended_at   TIMESTAMPTZ,
    is_active  BOOLEAN NOT NULL DEFAULT TRUE
);
