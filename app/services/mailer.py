"""Outbound transactional email via Postmark.

Klaviyo owns lifecycle email (flows, copy, timing); this mailer exists for
the one message that must carry a server-minted secret and arrive within
seconds: the magic login link, and the Founding Member welcome. Without
POSTMARK_SERVER_TOKEN it dry-runs to the log and returns False — logged, not
delivered — so delivery bookkeeping (welcome_sent_at) stays honest.
"""

import logging

import httpx

from ..config import settings

logger = logging.getLogger("hotelsave.mailer")

POSTMARK_EMAIL_URL = "https://api.postmarkapp.com/email"


def mask_recipient(addr: str) -> str:
    """fh…@outlook.com-style masking for logs and stored email events: the
    first two characters and the domain, never the full address."""
    local, _, domain = (addr or "").partition("@")
    return f"{local[:2]}\u2026@{domain}" if domain else (local[:2] + "\u2026")


def send_email(
    to: str,
    subject: str,
    html_body: str,
    text_body: str,
    *,
    kind: str = "transactional",
    user_id: int | None = None,
) -> str | None:
    """Send one transactional email. Returns the Postmark MessageID when
    accepted (truthy), None on failure or dry-run — callers that tell the user
    "check your inbox" should log loudly on a falsy result, and callers that
    record delivery (welcome_sent_at) must gate on it."""
    if not settings.postmark_server_token:
        # None, not an id: nothing was delivered. Callers that record delivery
        # (welcome_sent_at) must never mark a customer as emailed because the
        # token was missing; the magic-link caller only logs on a falsy result.
        logger.info("[postmark:dry-run] to=%s subject=%r\n%s", mask_recipient(to), subject, text_body)
        return None

    payload = {
        # The display name comes from here, never from Postmark's server or
        # signature settings (which once leaked the account name into mail
        # clients that fall back to it when From has no display name).
        "From": f"{settings.postmark_from_name} <{settings.postmark_from_email}>",
        "ReplyTo": settings.postmark_from_email,
        "To": to,
        "Subject": subject,
        "HtmlBody": html_body,
        "TextBody": text_body,
        "MessageStream": settings.postmark_message_stream,
    }
    headers = {
        "X-Postmark-Server-Token": settings.postmark_server_token,
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    try:
        resp = httpx.post(POSTMARK_EMAIL_URL, json=payload, headers=headers, timeout=10.0)
        resp.raise_for_status()
        body = resp.json() if resp.content else {}
        message_id = str(body.get("MessageID") or "")
        logger.info(
            "Postmark accepted %s mail: message_id=%s to=%s user_id=%s",
            kind, message_id or "?", mask_recipient(to), user_id,
        )
        return message_id or "accepted"
    except httpx.HTTPError:  # pragma: no cover - network path
        logger.exception("Postmark send failed for %s (%r)", mask_recipient(to), subject)
        return None


def magic_link_email(link: str, expires_minutes: int) -> tuple[str, str, str]:
    """(subject, html, text) for the magic sign-in email."""
    subject = "Your MyRoomWatch sign-in link"
    text = (
        f"Tap to sign in to MyRoomWatch:\n\n{link}\n\n"
        f"The link works once and expires in {expires_minutes} minutes.\n\n"
        "Next step: forward any refundable hotel confirmation to "
        "save@myroomwatch.com from this email address, and we'll start "
        "watching it.\n\n"
        "Didn't ask for this? Ignore this email - nothing changes without "
        "the link.\n\n"
        "MyRoomWatch · SIA ONEZERO, Latvia, EU · hello@myroomwatch.com"
    )
    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"></head>
<body style="margin:0;padding:0;background:#F4F6F8;font-family:Arial,Helvetica,sans-serif;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#F4F6F8;padding:24px 0;">
    <tr><td align="center">
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;background:#ffffff;border-radius:16px;padding:32px;">
        <tr><td style="font-size:18px;font-weight:bold;color:#0D2137;padding-bottom:20px;">MyRoomWatch</td></tr>
        <tr><td style="font-size:22px;font-weight:bold;color:#0D2137;padding-bottom:12px;">Sign in with one tap</td></tr>
        <tr><td style="font-size:15px;line-height:1.6;color:#3C4A5A;padding-bottom:24px;">
          This link signs you in to MyRoomWatch. It works once and expires in
          {expires_minutes} minutes.
        </td></tr>
        <tr><td style="padding-bottom:24px;">
          <a href="{link}" style="display:inline-block;background:#0A7A52;color:#ffffff;font-size:16px;font-weight:bold;text-decoration:none;padding:14px 26px;border-radius:12px;">Open my dashboard</a>
        </td></tr>
        <tr><td style="font-size:14px;line-height:1.6;color:#3C4A5A;border-top:1px solid #E5EAEF;padding-top:20px;padding-bottom:20px;">
          <strong>Next step:</strong> forward any refundable hotel confirmation
          to <strong>save@myroomwatch.com</strong> from this email address, and
          we'll start watching it before your free-cancellation deadline.
        </td></tr>
        <tr><td style="font-size:13px;line-height:1.6;color:#6B7A8A;">
          Didn't ask for this? Ignore this email — nothing changes without the
          link.
        </td></tr>
      </table>
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;padding:16px 8px;">
        <tr><td style="font-size:12px;color:#8A97A5;line-height:1.6;">
          MyRoomWatch · SIA ONEZERO, Latvia, EU · hello@myroomwatch.com
        </td></tr>
      </table>
    </td></tr>
  </table>
</body></html>"""
    return subject, html, text


def founding_welcome_email() -> tuple[str, str, str]:
    """(subject, html, text) for the Founding Member welcome, sent by the
    Stripe webhook on the first upgrade to pro. Watch-only copy."""
    subject = "You're a Founding Member"
    text = (
        "You're in — Founding Member at $49/year, billed annually. That rate "
        "stays locked for as long as your subscription stays active (the "
        "regular price after beta is $149/year).\n\n"
        "Every refundable booking you forward is now watched — no limit.\n\n"
        "Next step: forward your next refundable hotel confirmation to "
        "save@myroomwatch.com from this email address, and we'll start "
        "watching it before your free-cancellation deadline.\n\n"
        "Open your dashboard: https://www.myroomwatch.com/dashboard\n\n"
        "Cancel anytime by emailing hello@myroomwatch.com — you keep access "
        "until the end of your paid year. Changed your mind? The 30-day "
        "money-back guarantee applies — email hello@myroomwatch.com within "
        "30 days of payment for a full refund.\n\n"
        "MyRoomWatch · SIA ONEZERO, Latvia, EU · hello@myroomwatch.com"
    )
    html = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"></head>
<body style="margin:0;padding:0;background:#F4F6F8;font-family:Arial,Helvetica,sans-serif;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#F4F6F8;padding:24px 0;">
    <tr><td align="center">
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;background:#ffffff;border-radius:16px;padding:32px;">
        <tr><td style="font-size:18px;font-weight:bold;color:#0D2137;padding-bottom:20px;">MyRoomWatch</td></tr>
        <tr><td style="font-size:22px;font-weight:bold;color:#0D2137;padding-bottom:12px;">You're a Founding Member</td></tr>
        <tr><td style="font-size:15px;line-height:1.6;color:#3C4A5A;padding-bottom:16px;">
          Your plan is <strong>$49/year, billed annually</strong> — and that
          rate stays locked for as long as your subscription stays active.
          The regular price after beta is $149/year.
        </td></tr>
        <tr><td style="font-size:15px;line-height:1.6;color:#3C4A5A;padding-bottom:24px;">
          Every refundable booking you forward is now watched — no limit.
        </td></tr>
        <tr><td style="padding-bottom:24px;">
          <a href="https://www.myroomwatch.com/dashboard" style="display:inline-block;background:#0A7A52;color:#ffffff;font-size:16px;font-weight:bold;text-decoration:none;padding:14px 26px;border-radius:12px;">Open my dashboard</a>
        </td></tr>
        <tr><td style="font-size:14px;line-height:1.6;color:#3C4A5A;border-top:1px solid #E5EAEF;padding-top:20px;padding-bottom:20px;">
          <strong>Next step:</strong> forward your next refundable hotel
          confirmation to <strong>save@myroomwatch.com</strong> from this email
          address, and we'll start watching it before your free-cancellation
          deadline.
        </td></tr>
        <tr><td style="font-size:13px;line-height:1.6;color:#6B7A8A;">
          Cancel anytime by emailing hello@myroomwatch.com — you keep access
          until the end of your paid year. Changed your mind? The 30-day
          money-back guarantee applies — email hello@myroomwatch.com within
          30 days of payment for a full refund.
        </td></tr>
      </table>
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;padding:16px 8px;">
        <tr><td style="font-size:12px;color:#8A97A5;line-height:1.6;">
          MyRoomWatch · SIA ONEZERO, Latvia, EU · hello@myroomwatch.com
        </td></tr>
      </table>
    </td></tr>
  </table>
</body></html>"""
    return subject, html, text
