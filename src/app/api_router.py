from fastapi import APIRouter

from src.app.api import admin, feeds, public
from src.app.modules.auth import router as auth
from src.app.modules.media import router as media

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/auth", tags=["Auth"])
api_router.include_router(media.router, prefix="/media", tags=["Media"])

api_router.include_router(public.router, tags=["Public"])
api_router.include_router(admin.router, prefix="/admin", tags=["Admin Panel"])

api_router.include_router(feeds.router, prefix="/feed", tags=["Feeds"])
