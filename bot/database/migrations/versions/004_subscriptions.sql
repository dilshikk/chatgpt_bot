-- Миграция 004: система подписок и платёжные транзакции

-- Тарифные планы
CREATE TABLE IF NOT EXISTS plans (
    id              SERIAL          PRIMARY KEY,
    slug            VARCHAR(32)     NOT NULL UNIQUE,   -- 'free','basic','pro','unlimited'
    name            VARCHAR(64)     NOT NULL,
    price_uzs       INTEGER         NOT NULL DEFAULT 0, -- цена в тийинах (1 сум = 100 тийинов)
    duration_days   INTEGER         NOT NULL DEFAULT 30,
    daily_messages  INTEGER         NOT NULL DEFAULT 30,
    daily_tokens    INTEGER         NOT NULL DEFAULT 50000,
    allowed_models  TEXT[]          NOT NULL DEFAULT ARRAY['gpt-4o-mini'],
    max_file_size_mb FLOAT          NOT NULL DEFAULT 5.0,
    is_active       BOOLEAN         NOT NULL DEFAULT TRUE,
    sort_order      INTEGER         NOT NULL DEFAULT 0,
    created_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

-- Подписки пользователей
CREATE TABLE IF NOT EXISTS subscriptions (
    id              BIGSERIAL       PRIMARY KEY,
    user_id         BIGINT          NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    plan_id         INTEGER         NOT NULL REFERENCES plans(id),
    status          VARCHAR(16)     NOT NULL DEFAULT 'active'
                                    CHECK (status IN ('active','expired','cancelled','pending')),
    started_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    expires_at      TIMESTAMPTZ     NOT NULL,
    auto_renew      BOOLEAN         NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_sub_user_id    ON subscriptions(user_id);
CREATE INDEX IF NOT EXISTS idx_sub_status     ON subscriptions(user_id, status);
CREATE INDEX IF NOT EXISTS idx_sub_expires    ON subscriptions(expires_at) WHERE status='active';

-- Платёжные транзакции
CREATE TABLE IF NOT EXISTS transactions (
    id              BIGSERIAL       PRIMARY KEY,
    user_id         BIGINT          NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    plan_id         INTEGER         NOT NULL REFERENCES plans(id),
    subscription_id BIGINT          REFERENCES subscriptions(id),
    provider        VARCHAR(16)     NOT NULL CHECK (provider IN ('payme','click','uzum','alif','manual')),
    external_id     VARCHAR(128),                       -- ID транзакции у провайдера
    amount_uzs      INTEGER         NOT NULL,           -- в тийинах
    status          VARCHAR(16)     NOT NULL DEFAULT 'pending'
                                    CHECK (status IN ('pending','paid','cancelled','refunded','failed')),
    provider_data   JSONB           DEFAULT '{}',       -- сырой ответ провайдера
    created_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    paid_at         TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_txn_user_id     ON transactions(user_id);
CREATE INDEX IF NOT EXISTS idx_txn_external_id ON transactions(provider, external_id);
CREATE INDEX IF NOT EXISTS idx_txn_status      ON transactions(status);

-- Триггер updated_at для transactions
CREATE OR REPLACE TRIGGER trg_transactions_updated_at
    BEFORE UPDATE ON transactions
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- Базовые тарифы (начальные данные)
INSERT INTO plans (slug, name, price_uzs, duration_days, daily_messages, daily_tokens, allowed_models, sort_order)
VALUES
    ('free',      'Бесплатный',  0,          30,  20,   30000,  ARRAY['gpt-4o-mini'],            0),
    ('basic',     'Базовый',     4900000,    30,  100,  150000, ARRAY['gpt-4o-mini','gpt-4o'],   1),
    ('pro',       'Про',         9900000,    30,  500,  500000, ARRAY['gpt-4o-mini','gpt-4o','claude-3-5-haiku','claude-3-5-sonnet'], 2),
    ('unlimited', 'Безлимит',    19900000,   30,  9999, 9999999,ARRAY['gpt-4o-mini','gpt-4o','claude-3-5-haiku','claude-3-5-sonnet'], 3)
ON CONFLICT (slug) DO NOTHING;

INSERT INTO schema_migrations (version) VALUES ('004_subscriptions')
    ON CONFLICT DO NOTHING;
