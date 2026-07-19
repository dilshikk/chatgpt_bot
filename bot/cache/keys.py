"""Централизованные ключи Redis — ни одного магического строкового литерала."""


class CacheKeys:
    # Rate limiting
    @staticmethod
    def rate_limit(user_id: int) -> str:
        return f"rl:{user_id}"

    # Дневные лимиты (сбрасываются в 00:00 UTC)
    @staticmethod
    def daily_messages(user_id: int) -> str:
        return f"daily:msg:{user_id}"

    @staticmethod
    def daily_tokens(user_id: int) -> str:
        return f"daily:tok:{user_id}"

    # Кеш подписки пользователя (TTL 5 мин)
    @staticmethod
    def user_subscription(user_id: int) -> str:
        return f"sub:{user_id}"

    # Кеш тарифных планов (TTL 1 час)
    @staticmethod
    def plans_list() -> str:
        return "plans:all"

    # Pending платёж (TTL 30 мин)
    @staticmethod
    def pending_payment(user_id: int) -> str:
        return f"pay:pending:{user_id}"

    # Сессия Payme (TTL 24 ч)
    @staticmethod
    def payme_transaction(transaction_id: str) -> str:
        return f"payme:txn:{transaction_id}"

    # Click prepare (TTL 30 мин)
    @staticmethod
    def click_prepare(merchant_trans_id: str) -> str:
        return f"click:prep:{merchant_trans_id}"


K = CacheKeys  # Сокращение для удобства
