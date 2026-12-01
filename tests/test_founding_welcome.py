"""Founding Member welcome email: sent once by the Stripe webhook on the first
upgrade to pro, retried via Stripe redelivery after a failed send, and never
sent by subscription-lifecycle events."""

import pytest

from app import models


@pytest.fixture()
def outbox(monkeypatch):
    sent: list[tuple[str, str]] = []
    monkeypatch.setattr(
        "app.services.mailer.send_email",
        lambda to, subject, html, text: (sent.append((to, subject)), True)[1],
    )
    return sent


def _mock_webhook(monkeypatch, event: dict) -> None:
    monkeypatch.setattr(
        "app.services.stripe_service.verify_webhook", lambda payload, sig: event
    )


def _checkout_event():
    return {
        "id": "evt_welcome_1",
        "type": "checkout.session.completed",
        "data": {"object": {
            "id": "cs_welcome_1",
            "mode": "subscription",
            "payment_status": "paid",
            "customer": "cus_welcome1",
            "customer_details": {"email": "traveler@example.com"},
            "amount_total": 4900,
            "currency": "usd",
        }},
    }


def _user(db_session):
    session, _ = db_session
    session.expire_all()
    return session.query(models.User).filter_by(email="traveler@example.com").one()


def test_first_upgrade_sends_welcome_once(auth_client, db_session, outbox, monkeypatch):
    _mock_webhook(monkeypatch, _checkout_event())
    assert auth_client.post("/billing/webhook", json={}).status_code == 200
    assert outbox == [("traveler@example.com", "You're a Founding Member")]
    assert _user(db_session).welcome_sent_at is not None

    # Stripe redelivers the event: still 200, still pro, no second email.
    assert auth_client.post("/billing/webhook", json={}).status_code == 200
    assert len(outbox) == 1
    assert auth_client.get("/auth/me").json()["plan_status"] == "pro"


def test_failed_send_leaves_flag_null_and_retry_completes(
    auth_client, db_session, monkeypatch
):
    attempts = {"n": 0}

    def flaky(to, subject, html, text):
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise RuntimeError("postmark down")
        return True

    monkeypatch.setattr("app.services.mailer.send_email", flaky)
    _mock_webhook(monkeypatch, _checkout_event())

    # The crash is swallowed: webhook 200, plan applied, flag still null.
    assert auth_client.post("/billing/webhook", json={}).status_code == 200
    assert auth_client.get("/auth/me").json()["plan_status"] == "pro"
    assert _user(db_session).welcome_sent_at is None

    # Stripe's redelivery retries the send and completes it, with no second
    # plan change (the upgrade is already a no-op).
    assert auth_client.post("/billing/webhook", json={}).status_code == 200
    assert attempts["n"] == 2
    assert _user(db_session).welcome_sent_at is not None


def test_subscription_updated_never_sends_welcome(auth_client, db_session, outbox, monkeypatch):
    # Give the user a stripe customer id via a paid checkout first.
    _mock_webhook(monkeypatch, _checkout_event())
    assert auth_client.post("/billing/webhook", json={}).status_code == 200
    assert len(outbox) == 1

    _mock_webhook(monkeypatch, {
        "id": "evt_sub_upd",
        "type": "customer.subscription.updated",
        "data": {"object": {"customer": "cus_welcome1", "status": "active"}},
    })
    assert auth_client.post("/billing/webhook", json={}).status_code == 200
    assert len(outbox) == 1  # no welcome from lifecycle events
