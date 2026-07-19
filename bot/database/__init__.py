from aiogram import Router
from .start import router as start_router
from .chat import router as chat_router
from .voice import router as voice_router
from .image import router as image_router
from .document import router as document_router
from .settings import router as settings_router
from .errors import router as errors_router
from .admin import setup_admin_router


def setup_routers() -> Router:
    root = Router()
    root.include_router(setup_admin_router())
    root.include_router(start_router)
    root.include_router(voice_router)
    root.include_router(image_router)
    root.include_router(document_router)
    root.include_router(settings_router)
    root.include_router(chat_router)      # текст — последним (catch-all F.text)
    root.include_router(errors_router)
    return root
