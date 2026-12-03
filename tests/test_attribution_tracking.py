"""Attribution capture + verification events + Postmark webhook (3 Dec brief):
first-touch immutability, last-touch updates, Klaviyo Account Created/Verified
payloads, the one-time server CompleteRegistration, friendly verify failures,
the Postmark webhook's auth/suppression, and the magic-link resend contract."""

import logging

import pytest

from app import models
from app.config import settings


@pytest.fixture(autouse=True)
def _fresh_rate_limits():
    from app.services.ratelimit import magic_link_limiter
    magic_link_limiter.reset()
    yield
    magic_link_limiter.reset()


@pytest.fixture()
def klaviyo_events(monkeypatch):
    events: list[tuple[str, str, dict]] = []
    monkeypatch.setattr(
        "app.services.klaviyo.emit_event",
        lambda name, email, props: (events.append((name, email, props)), True)[1],
    )
    monkeypatch.setattr("app.services.klaviyo.upsert_profile", lambda *a, **k: "profile-id")
    monkeypatch.setattr("app.services.klaviyo.add_to_signups_list", lambda *a, **k: True)
    return events


@pytest.fixture()
def capi_events(monkeypatch):
    sent: list[dict] = []

    def fake_send(event_name, event_id, **kwargs):
        sent.append({"name": event_name, "id": event_id, **kwargs})
        return True

    monkeypatch.setattr("app.routers.auth.meta_capi.send_event", fake_send)
    return sent


ATTR = {
    "utm_source": "meta", "utm_medium": "paid_social", "utm_campaign": "mrw_adv",
    "utm_content": "S01", "utm_term": "123", "fbclid": "TEST",
    "fbp": "fb.1.111.222", "fbc": "fb.1.1760000000000.TEST",
    "ga_client_id": "555.666", "referrer": "https://l.facebook.com/",
    "landing_url": "https://www.myroomwatch.com/?utm_source=meta",
    "captured_at": "2026-12-03T10:00:00Z",
}


def _user(db_session, email="lead@example.com"):
    session, _ = db_session
    session.expire_all()
    return session.query(models.User).filter_by(email=email).one()


def test_signup_stores_attribution_and_sends_it_to_klaviyo(client, db_session, klaviyo_events):
    r = client.post(
        "/auth/magic-link",
        json={"email": "lead@example.com", "attribution": ATTR, "event_id": "lead-1"},
        headers={"referer": "https://www.myroomwatch.com/", "user-agent": "UA-test",
                 "x-forwarded-for": "203.0.113.9"},
    )
    assert r.status_code == 202
    u = _user(db_session)
    assert u.attr_first["utm_content"] == "S01"
    assert u.attr_last["utm_content"] == "S01"
    assert u.meta_fbp == "fb.1.111.222"
    assert u.meta_fbc == "fb.1.1760000000000.TEST"
    assert u.ga_client_id == "555.666"
    assert u.signup_ip == "203.0.113.9"
    assert u.signup_user_agent == "UA-test"

    created = [e for e in klaviyo_events if e[0] == "Account Created"]
    assert len(created) == 1
    props = created[0][2]
    assert props["first_utm_content"] == "S01"
    assert props["last_utm_source"] == "meta"
    assert props["fbclid"] == "TEST"
    assert props["fbp"] == "fb.1.111.222"
    assert props["ga_client_id"] == "555.666"
    assert props["signup_page"] == "home"
    # Never IP or UA toward Klaviyo.
    assert "203.0.113.9" not in str(props) and "UA-test" not in str(props)


def test_second_visit_updates_last_touch_only(client, db_session, klaviyo_events):
    client.post("/auth/magic-link", json={"email": "lead@example.com", "attribution": ATTR})
    second = dict(ATTR, utm_content="01-habits", utm_term="999")
    client.post("/auth/magic-link", json={"email": "lead@example.com", "attribution": second})
    u = _user(db_session)
    assert u.attr_first["utm_content"] == "S01"  # write-once
    assert u.attr_last["utm_content"] == "01-habits"
    # Only one Account Created (second request was an existing user).
    assert len([e for e in klaviyo_events if e[0] == "Account Created"]) == 1


def test_oversized_and_unknown_attribution_is_harmless(client, db_session):
    attr = {
        "utm_source": "x" * 5000,
        "landing_url": "https://example.com/" + "y" * 5000,
        "evil_key": "ignored",
        "utm_medium": "bad\x00chars\x07here",
    }
    r = client.post("/auth/magic-link", json={"email": "big@example.com", "attribution": attr})
    assert r.status_code == 202
    u = _user(db_session, "big@example.com")
    assert len(u.attr_first["utm_source"]) == 512
    assert len(u.attr_first["landing_url"]) == 2048
    assert "evil_key" not in u.attr_first
    assert "\x00" not in u.attr_first["utm_medium"]


def test_first_verification_fires_events_once(client, db_session, klaviyo_events, capi_events, monkeypatch):
    captured = {}
    monkeypatch.setattr(
        "app.routers.auth.mailer.send_email",
        lambda to, s, h, t, **k: (captured.update(link=t), "pm-msg-1")[1],
    )
    client.post("/auth/magic-link", json={"email": "lead@example.com", "attribution": ATTR})

    import re
    token = re.search(r"token=([^\s]+)", captured["link"]).group(1)
    r = client.get(f"/auth/magic-link/verify?token={token}", follow_redirects=False)
    assert r.status_code == 303
    u = _user(db_session)
    assert u.verified_at is not None
    assert f"&regid=reg-{u.id}" in r.headers["location"]
    assert "&new=1" in r.headers["location"]

    verified = [e for e in klaviyo_events if e[0] == "Account Verified"]
    assert len(verified) == 1
    assert verified[0][2]["first_utm_content"] == "S01"
    assert "verified_at" in verified[0][2]

    regs = [e for e in capi_events if e["name"] == "CompleteRegistration"]
    assert len(regs) == 1
    assert regs[0]["id"] == f"reg-{u.id}"
    assert regs[0]["fbp"] == "fb.1.111.222"
    assert regs[0]["client_ip"] == u.signup_ip
    assert regs[0]["external_id"]  # hashed user id present

    # A second sign-in: new link, verify again -> no second event, no regid.
    client.post("/auth/magic-link", json={"email": "lead@example.com"})
    token2 = re.search(r"token=([^\s]+)", captured["link"]).group(1)
    r2 = client.get(f"/auth/magic-link/verify?token={token2}", follow_redirects=False)
    assert r2.status_code == 303
    assert "regid=" not in r2.headers["location"]
    assert len([e for e in klaviyo_events if e[0] == "Account Verified"]) == 1
    assert len([e for e in capi_events if e["name"] == "CompleteRegistration"]) == 1


def test_verify_without_or_with_bad_token_redirects_friendly(client, caplog):
    with caplog.at_level(logging.INFO):
        r = client.get("/auth/magic-link/verify", follow_redirects=False)
        r2 = client.get("/auth/magic-link/verify?token=garbage", follow_redirects=False)
    assert r.status_code == 303 and "magic=invalid" in r.headers["location"]
    assert r2.status_code == 303 and "magic=invalid" in r2.headers["location"]
    # Our app log never carries the token (the test client's own request log does).
    app_log = " ".join(rec.getMessage() for rec in caplog.records if rec.name.startswith("hotelsave"))
    assert "garbage" not in app_log


def test_resend_flag_is_accepted_and_response_is_identical(client):
    a = client.post("/auth/magic-link", json={"email": "r@example.com"})
    b = client.post("/auth/magic-link", json={"email": "r@example.com", "resend": True})
    assert a.status_code == b.status_code == 202
    assert a.json() == b.json()


def _pm(client, payload, secret="pm_hook_secret"):
    headers = {"x-webhook-secret": secret} if secret else {}
    return client.post("/webhooks/postmark", json=payload, headers=headers)


def test_postmark_webhook_auth_and_suppression(client, db_session, monkeypatch, caplog):
    monkeypatch.setattr(settings, "postmark_webhook_secret", "pm_hook_secret")
    client.post("/auth/magic-link", json={"email": "bounce@example.com"})

    # Wrong/missing secret -> 401; right secret -> stored.
    assert _pm(client, {"RecordType": "Delivery"}, secret="wrong").status_code == 401
    assert client.post("/webhooks/postmark", json={"RecordType": "Delivery"}).status_code == 401

    ok = _pm(client, {
        "RecordType": "Delivery", "MessageID": "pm-1",
        "Recipient": "bounce@example.com", "DeliveredAt": "2026-12-03T10:00:00Z",
    })
    assert ok.status_code == 200
    with caplog.at_level(logging.INFO):
        hard = _pm(client, {
            "RecordType": "Bounce", "Type": "HardBounce", "MessageID": "pm-2",
            "Email": "bounce@example.com", "Description": "The address does not exist",
        })
    assert hard.status_code == 200
    assert "bounce@example.com" not in caplog.text  # masked everywhere

    session, _ = db_session
    session.expire_all()
    events = session.query(models.EmailEvent).all()
    assert {e.record_type for e in events} == {"Delivery", "Bounce"}
    assert all("@" not in (e.recipient_masked or "")[:2] for e in events)
    u = session.query(models.User).filter_by(email="bounce@example.com").one()
    assert u.email_suppressed_reason == "hard_bounce"

    # Suppressed address: magic-link still answers 202 but sends nothing.
    sent = []
    monkeypatch.setattr("app.routers.auth.mailer.send_email", lambda *a, **k: sent.append(1) or "x")
    r = client.post("/auth/magic-link", json={"email": "bounce@example.com"})
    assert r.status_code == 202
    assert sent == []


def test_postmark_webhook_refuses_everything_without_configured_secret(client):
    # settings.postmark_webhook_secret is unset by default -> fail closed.
    r = client.post(
        "/webhooks/postmark", json={"RecordType": "Delivery"},
        headers={"x-webhook-secret": ""},
    )
    assert r.status_code == 401
