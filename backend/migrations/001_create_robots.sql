CREATE TABLE IF NOT EXISTS robots (
    id          UUID PRIMARY KEY,
    name        VARCHAR(50) UNIQUE NOT NULL,
    secret_key  VARCHAR(255) NOT NULL,
    status      VARCHAR(20) NOT NULL DEFAULT 'offline',
    battery     INTEGER NOT NULL DEFAULT 0,
    ip_address  VARCHAR(45),
    last_seen   TIMESTAMPTZ,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
