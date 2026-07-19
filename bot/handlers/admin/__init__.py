from aiogram import Router
from .panel import router as panel_router
from .stats import router as stats_router
from .users import router as users_router
from .broadcast import router as broadcast_router
from .logs import router as logs_router


def setup_admin_router() -> Router:
    root = Router()
    root.include_router(panel_router)
    root.include_router(stats_router)
    root.include_router(users_router)
    root.include_router(broadcast_router)
    root.include_router(logs_router)
    return root
