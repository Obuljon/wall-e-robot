CREATE TABLE IF NOT EXISTS command_logs (
    id         UUID PRIMARY KEY,
    robot_id   UUID NOT NULL REFERENCES robots(id) ON DELETE CASCADE,
    admin_id   UUID NOT NULL REFERENCES admins(id) ON DELETE CASCADE,
    command    JSONB NOT NULL,
    sent_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
