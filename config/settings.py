"""Application settings loaded from environment variables."""

from __future__ import annotations

import json
from typing import Optional

from pydantic_settings import BaseSettings
from pydantic import BaseModel, Field


class MailboxConfig(BaseModel):
    """Configuration for a single monitored mailbox."""
    email: str
    password: str
    imap_host: str = "imap.yandex.ru"
    imap_port: int = 993
    smtp_host: str = "smtp.yandex.ru"
    smtp_port: int = 465


class Settings(BaseSettings):
    # --- Yandex Mail (multiple accounts) ---
    # JSON list: [{"email":"a@y.ru","password":"xxx"},{"email":"b@y.ru","password":"yyy"}]
    yandex_accounts: str = "[]"

    # Legacy single-account fallback (used if yandex_accounts is empty)
    yandex_imap_host: str = "imap.yandex.ru"
    yandex_imap_port: int = 993
    yandex_smtp_host: str = "smtp.yandex.ru"
    yandex_smtp_port: int = 465
    yandex_email: str = ""
    yandex_password: str = ""

    def get_mailboxes(self) -> list[MailboxConfig]:
        """Return list of all configured mailboxes."""
        mailboxes: list[MailboxConfig] = []

        # Parse JSON accounts list
        try:
            accounts = json.loads(self.yandex_accounts)
            for acc in accounts:
                mailboxes.append(MailboxConfig(
                    email=acc["email"],
                    password=acc["password"],
                    imap_host=acc.get("imap_host", self.yandex_imap_host),
                    imap_port=acc.get("imap_port", self.yandex_imap_port),
                    smtp_host=acc.get("smtp_host", self.yandex_smtp_host),
                    smtp_port=acc.get("smtp_port", self.yandex_smtp_port),
                ))
        except (json.JSONDecodeError, TypeError):
            pass

        # Fallback: if no accounts in JSON, use the legacy single env vars
        if not mailboxes and self.yandex_email:
            mailboxes.append(MailboxConfig(
                email=self.yandex_email,
                password=self.yandex_password,
                imap_host=self.yandex_imap_host,
                imap_port=self.yandex_imap_port,
                smtp_host=self.yandex_smtp_host,
                smtp_port=self.yandex_smtp_port,
            ))

        return mailboxes

    def get_mailbox_by_email(self, email_addr: str) -> Optional[MailboxConfig]:
        """Find a mailbox config by its email address."""
        for mb in self.get_mailboxes():
            if mb.email.lower() == email_addr.lower():
                return mb
        # Fallback to first mailbox if no match
        mailboxes = self.get_mailboxes()
        return mailboxes[0] if mailboxes else None

    # --- OpenAI ---
    openai_api_key: str = ""
    openai_model: str = "gpt-4o"

    # --- Bitrix24 ---
    bitrix24_webhook_url: str = ""

    # --- Manager ---
    manager_email: str = ""
    notify_manager_email: bool = True

    # --- Processing ---
    poll_interval_seconds: int = 120
    pilot_mode: bool = True
    confidence_threshold: float = 0.7

    # --- Database ---
    database_url: str = "postgresql+asyncpg://ai_secretary:secretpass@postgres:5432/ai_secretary"
    database_url_sync: str = "postgresql+psycopg2://ai_secretary:secretpass@postgres:5432/ai_secretary"

    # --- Redis ---
    redis_url: str = "redis://redis:6379/0"

    # --- Dashboard ---
    dashboard_secret_key: str = "change-me"
    dashboard_username: str = "admin"
    dashboard_password: str = "admin"

    # --- Telegram ---
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    # --- Company ---
    company_name: str = ""
    company_signature: str = ""

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}


settings = Settings()
