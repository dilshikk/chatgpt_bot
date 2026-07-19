from aiogram import Router
from .start import router as start_router
from .chat import router as chat_router
from .errors import router as errors_router
from .admin import setup_admin_router


def setup_routers() -> Router:
    root = Router()
    root.include_router(setup_admin_router())  # Admin первым — до general handlers
    root.include_router(start_router)
    root.include_router(chat_router)
    root.include_router(errors_router)
    return root
