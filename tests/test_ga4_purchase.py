"""GA4 Measurement Protocol purchase from the Stripe webhook: a ga:-prefixed
client_reference_id is attribution, never a user id; the MP call carries that
client id with transaction_id = the session id; a missing token or secret
skips the GA4 call without ever failing the webhook or the upgrade."""

import logging

import pytest

from app.config import settings


class _Resp:
    status_code = 204

    def raise_for_status(self):
        return None

    def json(self):
        return {}


@pytest.fixture()
def mp_calls(monkeypatch):
    calls: list[dict] = []

    def fake_post(url, *args, params=None, json=None, **kwargs):
        calls.append({"url": url, "params": params, "json": json})
        return _Resp()

    monkeypatch.setattr("app.services.ga4.httpx.post", fake_post)
    monkeypatch.setattr(settings, "ga4_measurement_api_secret", "ga4_secret_abc123")
    return calls


def _mock_webhook(monkeypatch, event: dict) -> None:
    monkeypatch.setattr(
        "app.services.stripe_service.verify_webhook", lambda payload, sig: event
    )


def _event(cref):
    return {
        "id": "evt_ga_1",
        "type": "checkout.session.completed",
        "data": {"object": {
            "id": "cs_ga_1",
            "mode": "subscription",
            "payment_status": "paid",
            "customer": "cus_ga1",
            "client_reference_id": cref,
            "customer_details": {"email": "traveler@example.com"},
            "amount_total": 4900,
            "currency": "usd",
        }},
    }


def test_ga_prefixed_cref_upgrades_by_email_and_sends_mp(
    auth_client, mp_calls, monkeypatch, caplog
):
    _mock_webhook(monkeypatch, _event("ga:1234567890.0987654321"))
    with caplog.at_level(logging.INFO):
        assert auth_client.post("/billing/webhook", json={}).status_code == 200

    # The ga: token must not have been treated as a user id: the email match
    # still upgraded the account.
    assert auth_client.get("/auth/me").json()["plan_status"] == "pro"

    assert len(mp_calls) == 1
    assert "google-analytics.com/mp/collect" in mp_calls[0]["url"]
    body = mp_calls[0]["json"]
    assert body["client_id"] == "1234567890.0987654321"
    ev = body["events"][0]
    assert ev["name"] == "purchase"
    assert ev["params"]["transaction_id"] == "cs_ga_1"  # dedup key = session id
    assert ev["params"]["value"] == 49.00
    assert ev["params"]["currency"] == "USD"
    assert ev["params"]["items"][0]["item_id"] == "myroomwatch-founding"
    assert mp_calls[0]["params"]["api_secret"] == "ga4_secret_abc123"
    # The secret goes to Google, never to the logs.
    assert "ga4_secret_abc123" not in caplog.text

    # Stripe redelivery: still 200, still pro, no second MP purchase.
    assert auth_client.post("/billing/webhook", json={}).status_code == 200
    assert auth_client.get("/auth/me").json()["plan_status"] == "pro"
    assert len(mp_calls) == 1


def test_null_cref_upgrades_without_mp_call(auth_client, mp_calls, monkeypatch):
    """No ga: token (the pre-GA4 Payment Link flow): upgrade via email, and no
    made-up client id is ever sent to Google."""
    _mock_webhook(monkeypatch, _event(None))
    assert auth_client.post("/billing/webhook", json={}).status_code == 200
    assert auth_client.get("/auth/me").json()["plan_status"] == "pro"
    assert mp_calls == []


def test_missing_secret_skips_ga4_and_still_200(auth_client, monkeypatch):
    calls: list = []
    monkeypatch.setattr(
        "app.services.ga4.httpx.post", lambda *a, **k: calls.append(1) or _Resp()
    )
    monkeypatch.setattr(settings, "ga4_measurement_api_secret", None)
    _mock_webhook(monkeypatch, _event("ga:111.222"))
    assert auth_client.post("/billing/webhook", json={}).status_code == 200
    assert auth_client.get("/auth/me").json()["plan_status"] == "pro"
    assert calls == []
