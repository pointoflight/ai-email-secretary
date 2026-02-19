"""Runtime settings endpoints."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from dashboard.backend.deps import AuthUser, DbSession
from src.db.orm import AppSetting

router = APIRouter(prefix="/api/settings", tags=["settings"])

EDITABLE_KEYS = [
    "manager_email",
    "notify_manager_email",
    "poll_interval_seconds",
    "pilot_mode",
    "confidence_threshold",
]


class SettingsOut(BaseModel):
    manager_email: str
    notify_manager_email: bool
    poll_interval_seconds: int
    pilot_mode: bool
    confidence_threshold: float


class SettingsUpdate(BaseModel):
    manager_email: str | None = None
    notify_manager_email: bool | None = None
    poll_interval_seconds: int | None = None
    pilot_mode: bool | None = None
    confidence_threshold: float | None = None


@router.get("", response_model=SettingsOut)
def get_settings(_user: AuthUser, db: DbSession):
    """Get current runtime settings."""
    from config.settings import settings as app_settings

    overrides = {}
    for row in db.query(AppSetting).filter(AppSetting.key.in_(EDITABLE_KEYS)).all():
        overrides[row.key] = row.value

    return SettingsOut(
        manager_email=overrides.get("manager_email", app_settings.manager_email),
        notify_manager_email=overrides.get(
            "notify_manager_email", str(app_settings.notify_manager_email)
        ).lower() in ("true", "1", "yes"),
        poll_interval_seconds=int(
            overrides.get("poll_interval_seconds", app_settings.poll_interval_seconds)
        ),
        pilot_mode=overrides.get("pilot_mode", str(app_settings.pilot_mode)).lower()
        in ("true", "1", "yes"),
        confidence_threshold=float(
            overrides.get("confidence_threshold", app_settings.confidence_threshold)
        ),
    )


@router.put("", response_model=SettingsOut)
def update_settings(data: SettingsUpdate, _user: AuthUser, db: DbSession):
    """Update runtime settings."""
    updates = data.model_dump(exclude_none=True)

    for key, value in updates.items():
        existing = db.query(AppSetting).filter_by(key=key).first()
        if existing:
            existing.value = str(value)
        else:
            db.add(AppSetting(key=key, value=str(value)))

    db.commit()
    return get_settings(_user=_user, db=db)
