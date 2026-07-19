-- Миграция 001: начальная схема
-- Применяется один раз при первом запуске

CREATE TABLE IF NOT EXISTS users (
    id              BIGSERIAL       PRIMARY KEY,
    telegram_id     BIGINT          NOT NULL UNIQUE,
    username        VARCHAR(64),
    first_name      VARCHAR(128),
    last_name       VARCHAR(128),
    language_code   VARCHAR(10)     DEFAULT 'ru',
    is_active       BOOLEAN         NOT NULL DEFAULT TRUE,
    is_blocked      BOOLEAN         NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_users_telegram_id ON users(telegram_id);

-- Диалоги: один пользователь может иметь много диалогов
CREATE TABLE IF NOT EXISTS dialogs (
    id          BIGSERIAL   PRIMARY KEY,
    user_id     BIGINT      NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    is_active   BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ended_at    TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_dialogs_user_id ON dialogs(user_id);
CREATE INDEX IF NOT EXISTS idx_dialogs_active  ON dialogs(user_id, is_active);

-- Сообщения: принадлежат диалогу
CREATE TABLE IF NOT EXISTS messages (
    id          BIGSERIAL       PRIMARY KEY,
    dialog_id   BIGINT          NOT NULL REFERENCES dialogs(id) ON DELETE CASCADE,
    user_id     BIGINT          NOT NULL REFERENCES users(id)   ON DELETE CASCADE,
    role        VARCHAR(16)     NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    content     TEXT            NOT NULL,
    tokens_used INTEGER         DEFAULT 0,
    created_at  TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_messages_dialog_id   ON messages(dialog_id);
CREATE INDEX IF NOT EXISTS idx_messages_user_id     ON messages(user_id);
CREATE INDEX IF NOT EXISTS idx_messages_created_at  ON messages(dialog_id, created_at DESC);

-- Функция автообновления updated_at
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE TRIGGER trg_users_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- Таблица применённых миграций
CREATE TABLE IF NOT EXISTS schema_migrations (
    version     VARCHAR(64)  PRIMARY KEY,
    applied_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

INSERT INTO schema_migrations (version) VALUES ('001_initial')
    ON CONFLICT DO NOTHING;
