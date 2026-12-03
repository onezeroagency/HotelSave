"""Inbound service webhooks that are not Stripe. Today: Postmark delivery,
bounce and spam-complaint callbacks for transactional mail.

Authentication: the webhook URL configured in Postmark must present the shared
secret from POSTMARK_WEBHOOK_SECRET, either as HTTP Basic auth password or in
an X-Webhook-Secret header. Constant-time compare; 401 on mismatch; with no
secret configured the endpoint refuses everything (fail closed)."""

import base64
import hmac
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..config import settings
from ..database import get_db
from ..services.mailer import mask_recipient

logger = logging.getLogger("hotelsave.webhooks")

router = APIRouter(prefix="/webhooks", tags=["webhooks"])

_HANDLED = {"Delivery", "Bounce", "SpamComplaint", "SubscriptionChange"}
# Postmark bounce types that mean "stop sending to this address".
_HARD_BOUNCES = {"HardBounce", "BadEmailAddress", "ManuallyDeactivated", "Blocked"}


def _secret_ok(request: Request) -> bool:
    secret = settings.postmark_webhook_secret
    if not secret:
        return False
    header = request.headers.get("x-webhook-secret") or ""
    if header and hmac.compare_digest(header, secret):
        return True
    auth = request.headers.get("authorization") or ""
    if auth.lower().startswith("basic "):
        try:
            decoded = base64.b64decode(auth[6:]).decode("utf-8", "replace")
        except Exception:
            return False
        _, _, password = decoded.partition(":")
        return hmac.compare_digest(password, secret)
    return False


def _parse_when(value) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


@router.post("/postmark", status_code=status.HTTP_200_OK)
async def postmark_webhook(request: Request, db: Session = Depends(get_db)) -> dict:
    if not _secret_ok(request):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unauthorized")
    try:
        payload = await request.json()
        if not isinstance(payload, dict):
            raise ValueError
    except Exception:
        return {"received": True}

    record_type = str(payload.get("RecordType") or "")
    if record_type not in _HANDLED:
        return {"received": True}

    recipient = str(payload.get("Recipient") or payload.get("Email") or "")
    message_id = str(payload.get("MessageID") or "")[:64]
    bounce_type = str(payload.get("Type") or "")[:64] or None
    description = str(payload.get("Description") or payload.get("Details") or "")[:512] or None
    occurred_at = _parse_when(
        payload.get("DeliveredAt") or payload.get("BouncedAt") or payload.get("ChangedAt")
    )

    user = None
    if recipient:
        user = db.scalar(
            select(models.User).where(models.User.email == recipient.strip().lower())
        )

    db.add(models.EmailEvent(
        message_id=message_id or None,
        record_type=record_type,
        recipient_masked=mask_recipient(recipient) if recipient else None,
        bounce_type=bounce_type,
        description=description,
        user_id=user.id if user else None,
        occurred_at=occurred_at,
    ))

    # A hard bounce or spam complaint suppresses future magic-link sends to
    # the address; the signup/sign-in responses stay neutral either way.
    suppress_reason = None
    if record_type == "SpamComplaint":
        suppress_reason = "spam_complaint"
    elif record_type == "Bounce" and (bounce_type in _HARD_BOUNCES):
        suppress_reason = "hard_bounce"
    if user and suppress_reason and not user.email_suppressed_at:
        user.email_suppressed_at = datetime.now(timezone.utc)
        user.email_suppressed_reason = suppress_reason
    db.commit()

    logger.info(
        "Postmark %s: message_id=%s recipient=%s%s",
        record_type, message_id or "?",
        mask_recipient(recipient) if recipient else "?",
        f" (suppressed: {suppress_reason})" if (user and suppress_reason) else "",
    )
    return {"received": True}
