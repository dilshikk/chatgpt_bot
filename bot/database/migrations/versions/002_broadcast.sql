-- Миграция 002: таблица рассылок и расширение users

-- История рассылок
CREATE TABLE IF NOT EXISTS broadcasts (
    id           BIGSERIAL    PRIMARY KEY,
    admin_id     BIGINT       NOT NULL,
    text         TEXT         NOT NULL,
    total        INTEGER      NOT NULL DEFAULT 0,
    sent         INTEGER      NOT NULL DEFAULT 0,
    failed       INTEGER      NOT NULL DEFAULT 0,
    status       VARCHAR(16)  NOT NULL DEFAULT 'pending'
                              CHECK (status IN ('pending', 'running', 'done', 'cancelled')),
    created_at   TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    finished_at  TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_broadcasts_admin_id  ON broadcasts(admin_id);
CREATE INDEX IF NOT EXISTS idx_broadcasts_status    ON broadcasts(status);

-- Добавляем поле last_active в users
ALTER TABLE users ADD COLUMN IF NOT EXISTS last_active_at TIMESTAMPTZ;

-- Индекс для поиска активных пользователей
CREATE INDEX IF NOT EXISTS idx_users_last_active ON users(last_active_at DESC NULLS LAST);

INSERT INTO schema_migrations (version) VALUES ('002_broadcast')
    ON CONFLICT DO NOTHING;
