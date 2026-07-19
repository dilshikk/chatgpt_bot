from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class User:
    id: int
    telegram_id: int
    username: str | None
    first_name: str | None
    last_name: str | None
    language_code: str
    is_active: bool
    is_blocked: bool
    created_at: datetime
    updated_at: datetime

    @property
    def full_name(self) -> str:
        parts = filter(None, [self.first_name, self.last_name])
        return " ".join(parts) or f"User#{self.telegram_id}"


@dataclass(frozen=True, slots=True)
class Dialog:
    id: int
    user_id: int
    is_active: bool
    created_at: datetime
    ended_at: datetime | None


@dataclass(frozen=True, slots=True)
class Message:
    id: int
    dialog_id: int
    user_id: int
    role: str  # 'user' | 'assistant' | 'system'
    content: str
    tokens_used: int
    created_at: datetime

    def to_openai_dict(self) -> dict[str, str]:
        return {"role": self.role, "content": self.content}
        




from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class User:
    id: int
    telegram_id: int
    username: str | None
    first_name: str | None
    last_name: str | None
    language_code: str
    is_active: bool
    is_blocked: bool
    last_active_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @property
    def full_name(self) -> str:
        parts = filter(None, [self.first_name, self.last_name])
        return " ".join(parts) or f"User#{self.telegram_id}"

    @property
    def mention(self) -> str:
        if self.username:
            return f"@{self.username}"
        return f'<a href="tg://user?id={self.telegram_id}">{self.full_name}</a>'


@dataclass(frozen=True, slots=True)
class Dialog:
    id: int
    user_id: int
    is_active: bool
    created_at: datetime
    ended_at: datetime | None


@dataclass(frozen=True, slots=True)
class Message:
    id: int
    dialog_id: int
    user_id: int
    role: str
    content: str
    tokens_used: int
    created_at: datetime

    def to_openai_dict(self) -> dict[str, str]:
        return {"role": self.role, "content": self.content}


@dataclass(frozen=True, slots=True)
class Broadcast:
    id: int
    admin_id: int
    text: str
    total: int
    sent: int
    failed: int
    status: str  # pending | running | done | cancelled
    created_at: datetime
    finished_at: datetime | None

    @property
    def progress_pct(self) -> float:
        if self.total == 0:
            return 0.0
        return (self.sent + self.failed) / self.total * 100

    @property
    def progress_bar(self) -> str:
        filled = int(self.progress_pct / 10)
        return "█" * filled + "░" * (10 - filled)


@dataclass(frozen=True, slots=True)
class GlobalStats:
    total_users: int
    active_today: int
    active_week: int
    new_today: int
    new_week: int
    total_messages: int
    messages_today: int
    total_tokens: int
    tokens_today: int
    blocked_users: int

