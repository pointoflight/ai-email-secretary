"""Tests for Bitrix24 CRM client (with mocked HTTP)."""

import pytest
from unittest.mock import patch, MagicMock
from src.crm.client import (
    find_contact_by_email,
    find_leads_by_contact,
    create_lead,
    update_lead,
    add_timeline_comment,
)


@pytest.fixture(autouse=True)
def reset_rate_limit():
    """Reset the rate limit timer between tests."""
    import src.crm.client as mod
    mod._last_request_time = 0.0
    mod.RATE_LIMIT_INTERVAL = 0.0
    yield
    mod.RATE_LIMIT_INTERVAL = 0.5


class TestFindContact:
    @patch("src.crm.client.httpx.Client")
    def test_found(self, mock_client_cls):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"result": [{"ID": "42"}]}
        mock_client = MagicMock()
        mock_client.__enter__ = lambda s: s
        mock_client.__exit__ = MagicMock(return_value=False)
        mock_client.post.return_value = mock_resp
        mock_client_cls.return_value = mock_client

        result = find_contact_by_email("test@example.com")
        assert result == 42

    @patch("src.crm.client.httpx.Client")
    def test_not_found(self, mock_client_cls):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"result": []}
        mock_client = MagicMock()
        mock_client.__enter__ = lambda s: s
        mock_client.__exit__ = MagicMock(return_value=False)
        mock_client.post.return_value = mock_resp
        mock_client_cls.return_value = mock_client

        result = find_contact_by_email("unknown@example.com")
        assert result is None


class TestCreateLead:
    @patch("src.crm.client.httpx.Client")
    def test_create(self, mock_client_cls):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"result": 100}
        mock_client = MagicMock()
        mock_client.__enter__ = lambda s: s
        mock_client.__exit__ = MagicMock(return_value=False)
        mock_client.post.return_value = mock_resp
        mock_client_cls.return_value = mock_client

        lead_id = create_lead({"TITLE": "Test Lead"})
        assert lead_id == 100


class TestUpdateLead:
    @patch("src.crm.client.httpx.Client")
    def test_update(self, mock_client_cls):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"result": True}
        mock_client = MagicMock()
        mock_client.__enter__ = lambda s: s
        mock_client.__exit__ = MagicMock(return_value=False)
        mock_client.post.return_value = mock_resp
        mock_client_cls.return_value = mock_client

        result = update_lead(100, {"TITLE": "Updated"})
        assert result is True
