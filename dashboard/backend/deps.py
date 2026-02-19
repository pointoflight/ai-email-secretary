"""FastAPI dependencies for the dashboard backend."""

from __future__ import annotations

import secrets
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from sqlalchemy.orm import Session

from config.settings import settings
from src.db.database import SyncSessionLocal

security = HTTPBasic()


def get_db() -> Session:
    """Provide a synchronous DB session."""
    session = SyncSessionLocal()
    try:
        yield session
    finally:
        session.close()


def verify_credentials(
    credentials: Annotated[HTTPBasicCredentials, Depends(security)],
) -> str:
    """Verify HTTP Basic auth credentials."""
    correct_user = secrets.compare_digest(
        credentials.username.encode("utf8"),
        settings.dashboard_username.encode("utf8"),
    )
    correct_pass = secrets.compare_digest(
        credentials.password.encode("utf8"),
        settings.dashboard_password.encode("utf8"),
    )
    if not (correct_user and correct_pass):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Basic"},
        )
    return credentials.username


DbSession = Annotated[Session, Depends(get_db)]
AuthUser = Annotated[str, Depends(verify_credentials)]
