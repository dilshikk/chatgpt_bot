-- Миграция 003: настройки пользователя и расширение messages

-- Настройки пользователя
ALTER TABLE users ADD COLUMN IF NOT EXISTS preferred_model    VARCHAR(64)  DEFAULT 'gpt-4o-mini';
ALTER TABLE users ADD COLUMN IF NOT EXISTS response_style    VARCHAR(32)  DEFAULT 'balanced';
ALTER TABLE users ADD COLUMN IF NOT EXISTS daily_limit       INTEGER      DEFAULT 100;
ALTER TABLE users ADD COLUMN IF NOT EXISTS total_tokens_used BIGINT       DEFAULT 0;

-- Тип медиа в сообщениях
ALTER TABLE messages ADD COLUMN IF NOT EXISTS media_type   VARCHAR(16) DEFAULT 'text'
    CHECK (media_type IN ('text', 'voice', 'image', 'document'));
ALTER TABLE messages ADD COLUMN IF NOT EXISTS media_file_id VARCHAR(256);

-- Индекс для фильтрации по типу медиа
CREATE INDEX IF NOT EXISTS idx_messages_media_type ON messages(media_type);

INSERT INTO schema_migrations (version) VALUES ('003_user_settings')
    ON CONFLICT DO NOTHING;
