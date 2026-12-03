"""Ad attribution storage: first/last touch on the user row and the flat
property sets Klaviyo and Meta CAPI read from it.

First touch is write-once (set when the user row first gets any attribution);
last touch updates whenever a request carries campaign evidence. fbp/fbc live
on the existing meta_fbp/meta_fbc columns the CAPI Purchase already reads."""

from datetime import datetime, timezone

from .. import models, schemas

TOUCH_KEYS = (
    "utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term",
    "fbclid", "gclid", "referrer", "landing_url", "captured_at",
)


def _touch(attr: "schemas.Attribution") -> dict:
    """Compact dict of the touch keys that are present (no empty values)."""
    out = {}
    for k in TOUCH_KEYS:
        v = getattr(attr, k, None)
        if v:
            out[k] = v
    return out


def _has_campaign_evidence(touch: dict) -> bool:
    return any(touch.get(k) for k in ("utm_source", "utm_medium", "utm_campaign",
                                      "utm_content", "utm_term", "fbclid", "gclid"))


def apply_to_user(
    user: "models.User",
    attr: "schemas.Attribution | None",
    *,
    created: bool,
    client_ip: str | None,
    user_agent: str | None,
) -> None:
    """Fold a request's attribution into the user row. Mutates, does not
    commit. Safe to call with attr=None (only signup IP/UA on creation)."""
    now = datetime.now(timezone.utc)
    if created or not user.signup_ip:
        user.signup_ip = (client_ip or None) and client_ip[:64]
    if created or not user.signup_user_agent:
        user.signup_user_agent = (user_agent or None) and user_agent[:512]

    if attr is None:
        return
    touch = _touch(attr)
    changed = False
    if touch:
        if not user.attr_first:  # write-once
            user.attr_first = touch
            changed = True
        if _has_campaign_evidence(touch):
            user.attr_last = touch
            changed = True
    # Identifier cookies: newest value wins (they rotate per browser).
    if attr.fbp:
        user.meta_fbp = attr.fbp[:128]
        changed = True
    if attr.fbc:
        user.meta_fbc = attr.fbc[:512]
        changed = True
    if attr.ga_client_id:
        user.ga_client_id = attr.ga_client_id[:64]
        changed = True
    if changed:
        user.attribution_updated_at = now


def klaviyo_properties(user: "models.User", *, signup_page: str | None = None) -> dict:
    """Flat attribution properties for the Account Created / Account Verified
    events and the profile upsert. Empty keys are omitted; never IP or UA."""
    out: dict = {}
    first = user.attr_first or {}
    last = user.attr_last or {}
    for k in ("utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term"):
        if first.get(k):
            out[f"first_{k}"] = first[k]
        if last.get(k):
            out[f"last_{k}"] = last[k]
    for src in (last, first):  # newest first for the shared identifiers
        for k in ("fbclid", "gclid", "referrer", "landing_url"):
            if src.get(k) and k not in out:
                out[k] = src[k]
    if user.meta_fbp:
        out["fbp"] = user.meta_fbp
    if user.meta_fbc:
        out["fbc"] = user.meta_fbc
    if user.ga_client_id:
        out["ga_client_id"] = user.ga_client_id
    if signup_page:
        out["signup_page"] = signup_page
    return out
