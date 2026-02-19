"""Tests for email filters — spam, auto-reply, and relevance detection."""

import pytest
from src.models.schemas import IncomingEmail, FilterReason
from src.email.filters import (
    check_auto_reply,
    check_spam,
    check_relevance_quick,
    run_all_filters,
)


def _make_email(**kwargs) -> IncomingEmail:
    defaults = {
        "uid": 1,
        "message_id": "<test@example.com>",
        "from_email": "client@example.com",
        "from_name": "Test Client",
        "subject": "Price inquiry",
        "body_text": "Hello, I need a quote for bearings.",
        "raw_eml": b"",
    }
    defaults.update(kwargs)
    return IncomingEmail(**defaults)


class TestAutoReplyFilter:
    def test_normal_email_passes(self):
        email = _make_email()
        skip, reason = check_auto_reply(email)
        assert not skip
        assert reason is None

    def test_ooo_subject_detected(self):
        email = _make_email(subject="Out of Office: John Doe")
        skip, reason = check_auto_reply(email)
        assert skip
        assert reason == FilterReason.AUTO_REPLY

    def test_automatic_reply_subject(self):
        email = _make_email(subject="Automatic reply: Re: Your inquiry")
        skip, reason = check_auto_reply(email)
        assert skip
        assert reason == FilterReason.AUTO_REPLY

    def test_russian_autoreply_subject(self):
        email = _make_email(subject="Автоответ: Я в отпуске")
        skip, reason = check_auto_reply(email)
        assert skip
        assert reason == FilterReason.AUTO_REPLY

    def test_delivery_failure_subject(self):
        email = _make_email(subject="Mail delivery failed: returning message to sender")
        skip, reason = check_auto_reply(email)
        assert skip
        assert reason == FilterReason.AUTO_REPLY

    def test_auto_submitted_header(self):
        raw = b"From: test@example.com\r\nAuto-Submitted: auto-replied\r\n\r\nI am out of office."
        email = _make_email(raw_eml=raw)
        skip, reason = check_auto_reply(email)
        assert skip
        assert reason == FilterReason.AUTO_REPLY

    def test_precedence_bulk_header(self):
        raw = b"From: newsletter@example.com\r\nPrecedence: bulk\r\n\r\nContent."
        email = _make_email(raw_eml=raw)
        skip, reason = check_auto_reply(email)
        assert skip
        assert reason == FilterReason.AUTO_REPLY


class TestSpamFilter:
    def test_normal_email_passes(self):
        email = _make_email()
        skip, reason = check_spam(email)
        assert not skip

    def test_noreply_sender_filtered(self):
        email = _make_email(from_email="noreply@service.com")
        skip, reason = check_spam(email)
        assert skip
        assert reason == FilterReason.SPAM

    def test_mailer_daemon_filtered(self):
        email = _make_email(from_email="MAILER-DAEMON@mail.ru")
        skip, reason = check_spam(email)
        assert skip
        assert reason == FilterReason.SPAM

    def test_empty_email_filtered(self):
        email = _make_email(body_text="", body_html="")
        email.attachments = []
        skip, reason = check_spam(email)
        assert skip
        assert reason == FilterReason.SPAM


class TestRelevanceQuickFilter:
    def test_business_email_passes(self):
        email = _make_email(body_text="We need a quote for 100 bearings SKF 6205.")
        skip, reason = check_relevance_quick(email)
        assert not skip

    def test_newsletter_filtered(self):
        email = _make_email(
            body_text="Check out our new products! Click here to unsubscribe from this рассылка."
        )
        skip, reason = check_relevance_quick(email)
        assert skip
        assert reason == FilterReason.IRRELEVANT


class TestRunAllFilters:
    def test_normal_email_passes_all(self):
        email = _make_email()
        skip, reason = run_all_filters(email)
        assert not skip
        assert reason is None

    def test_auto_reply_caught_first(self):
        email = _make_email(subject="Out of Office")
        skip, reason = run_all_filters(email)
        assert skip
        assert reason == FilterReason.AUTO_REPLY
