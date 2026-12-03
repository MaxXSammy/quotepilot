from fastapi import APIRouter, Depends

from app.api.deps import get_settings
from app.api.schemas import AppConfig, Health
from app.config import Settings

router = APIRouter(tags=["system"])


@router.get("/health", response_model=Health)
def health() -> Health:
    return Health(status="ok")


@router.get("/config", response_model=AppConfig)
def config(settings: Settings = Depends(get_settings)) -> AppConfig:
    return AppConfig(demo_mode=settings.demo_mode, extraction_mode="offline")
