"""Unit tests for pure domain rules: normalisation, money, dates, lifecycle, signatures."""

from __future__ import annotations

import base64
import hashlib
import hmac
from datetime import UTC, datetime, timedelta

import pytest

from app.domain.dates import parse_woo_gmt, to_woo_gmt
from app.domain.lifecycle import LifecycleThresholds, compute_lifecycle
from app.domain.money import from_cents, to_cents
from app.domain.normalize import (
    matching_email,
    normalize_country,
    normalize_email,
    normalize_name,
    normalize_phone,
)
from app.domain.webhook_signature import compute_signature, verify_signature
from app.models.enums import LifecycleStage

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


class TestNormalize:
    @pytest.mark.parametrize(("raw", "expected"), [
        ("  Jane.Doe@Example.COM ", "jane.doe@example.com"),
        ("bob@example.org", "bob@example.org"),
        ("", None), (None, None), ("not-an-email", None), ("a@b", None), ("two@@example.com", None),
    ])
    def test_normalize_email(self, raw, expected):
        assert normalize_email(raw) == expected

    def test_matching_email_ignores_plus_tags_everywhere(self):
        assert matching_email("priya.nair+orders@example.com") == "priya.nair@example.com"

    def test_matching_email_ignores_gmail_dots_only_for_gmail(self):
        assert matching_email("J.O.H.N@googlemail.com") == "john@gmail.com"
        assert matching_email("j.o.h.n@example.com") == "j.o.h.n@example.com"

    @pytest.mark.parametrize(("raw", "expected"), [
        ("+1 (503) 555-0131", "5035550131"),
        ("503-555-0131", "5035550131"),
        ("+44 20 7946 0031", "2079460031"),
        ("12345", None), (None, None), ("", None),
    ])
    def test_normalize_phone(self, raw, expected):
        assert normalize_phone(raw) == expected

    def test_normalize_name_strips_accents_and_spaces(self):
        assert normalize_name("  Léa   Moreau ") == "lea moreau"

    @pytest.mark.parametrize(("raw", "expected"),
                             [("us", "US"), (" gb ", "GB"), ("USA", None), ("1A", None), ("", None)])
    def test_normalize_country(self, raw, expected):
        assert normalize_country(raw) == expected


class TestMoney:
    @pytest.mark.parametrize(("raw", "cents"), [
        ("29.35", 2935), ("0", 0), ("", 0), (None, 0), (10, 1000), ("1.005", 101), ("99.994", 9999),
    ])
    def test_to_cents(self, raw, cents):
        assert to_cents(raw) == cents

    def test_to_cents_rejects_garbage(self):
        with pytest.raises(ValueError):
            to_cents("twelve")

    def test_from_cents(self):
        assert from_cents(2935) == "29.35"
        assert from_cents(0) == "0.00"


class TestDates:
    def test_parse_woo_gmt_without_offset_is_utc(self):
        assert parse_woo_gmt("2017-03-22T16:28:02") == datetime(2017, 3, 22, 16, 28, 2, tzinfo=UTC)

    def test_parse_woo_gmt_with_z_and_offset(self):
        assert parse_woo_gmt("2017-03-22T16:28:02Z") == datetime(2017, 3, 22, 16, 28, 2, tzinfo=UTC)
        assert parse_woo_gmt("2017-03-22T18:28:02+02:00") == datetime(2017, 3, 22, 16, 28, 2, tzinfo=UTC)

    @pytest.mark.parametrize("raw", [None, "", "yesterday"])
    def test_parse_woo_gmt_invalid(self, raw):
        assert parse_woo_gmt(raw) is None

    def test_to_woo_gmt(self):
        assert to_woo_gmt(datetime(2026, 1, 2, 3, 4, 5, 999, tzinfo=UTC)) == "2026-01-02T03:04:05"


class TestLifecycle:
    def ago(self, days: int) -> datetime:
        return NOW - timedelta(days=days)

    @pytest.mark.parametrize(("count", "first", "last", "stage"), [
        (0, None, None, LifecycleStage.LEAD),
        (1, 10, 10, LifecycleStage.NEW),
        (2, 30, 5, LifecycleStage.NEW),          # boundary: first order exactly 30 days ago
        (2, 31, 5, LifecycleStage.ACTIVE),
        (1, 90, 90, LifecycleStage.ACTIVE),      # boundary: 90 days is still active
        (1, 91, 91, LifecycleStage.AT_RISK),
        (3, 200, 20, LifecycleStage.LOYAL),
        (5, 400, 120, LifecycleStage.AT_RISK),   # loyal history but drifting
        (1, 180, 180, LifecycleStage.AT_RISK),
        (2, 300, 181, LifecycleStage.LAPSED),
    ])
    def test_stages(self, count, first, last, stage):
        f = self.ago(first) if first is not None else None
        ln = self.ago(last) if last is not None else None
        assert compute_lifecycle(count, f, ln, NOW) == stage

    def test_custom_thresholds(self):
        t = LifecycleThresholds(new_days=7, active_days=30, at_risk_days=60, loyal_min_orders=10)
        assert compute_lifecycle(3, self.ago(40), self.ago(40), NOW, t) == LifecycleStage.AT_RISK
        assert compute_lifecycle(3, self.ago(100), self.ago(10), NOW, t) == LifecycleStage.ACTIVE


class TestWebhookSignature:
    BODY = b'{"id":1001,"status":"processing"}'

    def test_matches_official_algorithm(self):
        expected = base64.b64encode(hmac.new(b"s3cret", self.BODY, hashlib.sha256).digest()).decode()
        assert compute_signature("s3cret", self.BODY) == expected

    def test_verify_accepts_valid_and_whitespace(self):
        sig = compute_signature("s3cret", self.BODY)
        assert verify_signature("s3cret", self.BODY, sig)
        assert verify_signature("s3cret", self.BODY, f"  {sig} ")

    @pytest.mark.parametrize(("secret", "body", "header"), [
        ("s3cret", b'{"id":1001,"status":"completed"}', "use-valid"),  # tampered body
        ("wrong", BODY, "use-valid"),                                   # wrong secret
        ("s3cret", BODY, None),                                         # missing header
        ("", BODY, "use-valid"),                                        # no secret configured: fail closed
        ("s3cret", BODY, "not-base64-☃"),
    ])
    def test_verify_rejects(self, secret, body, header):
        if header == "use-valid":
            header = compute_signature("s3cret", self.BODY)
        assert not verify_signature(secret, body, header)
