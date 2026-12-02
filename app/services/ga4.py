"""GA4 Measurement Protocol: the Stripe webhook's server-side `purchase`.

The browser cannot carry the gtag linker across buy.stripe.com, so the
checkout CTA passes the GA4 client id through Stripe as
client_reference_id="ga:{client_id}" and the webhook reports the sale here
with transaction_id = the Checkout Session id — GA4 then deduplicates it
against the dashboard's browser `purchase` with the same transaction_id.

Mirrors meta_capi's guarantees: never raises, never logs the API secret, and
a missing secret or client id just logs and skips — measurement must never
fail the webhook or the plan upgrade."""

import logging

import httpx

from ..config import settings

logger = logging.getLogger("hotelsave.ga4")

MP_URL = "https://www.google-analytics.com/mp/collect"
MP_DEBUG_URL = "https://www.google-analytics.com/debug/mp/collect"


def send_purchase(client_id: str, transaction_id: str, value: float, currency: str) -> bool:
    """Send one Measurement Protocol purchase event. True when Google accepted."""
    if not settings.ga4_measurement_api_secret:
        logger.info(
            "GA4 purchase skipped (GA4_MEASUREMENT_API_SECRET not set): transaction %s",
            transaction_id,
        )
        return False
    if not client_id:
        logger.info("GA4 purchase skipped (no client id): transaction %s", transaction_id)
        return False

    payload = {
        "client_id": client_id,
        "events": [
            {
                "name": "purchase",
                "params": {
                    "transaction_id": transaction_id,
                    "value": value,
                    "currency": currency,
                    "engagement_time_msec": 1,
                    "items": [
                        {
                            "item_id": "myroomwatch-founding",
                            "item_name": "Founding Member",
                            "price": value,
                            "quantity": 1,
                        }
                    ],
                },
            }
        ],
    }
    url = MP_DEBUG_URL if settings.ga4_mp_debug else MP_URL
    try:
        resp = httpx.post(
            url,
            params={
                "measurement_id": settings.ga4_measurement_id,
                "api_secret": settings.ga4_measurement_api_secret,
            },
            json=payload,
            timeout=5.0,
        )
        if resp.status_code < 300:
            logger.info(
                "GA4 purchase sent (%s): transaction %s",
                settings.ga4_measurement_id, transaction_id,
            )
            return True
        logger.warning(
            "GA4 purchase rejected (HTTP %s): transaction %s",
            resp.status_code, transaction_id,
        )
        return False
    except Exception as exc:  # exception text can embed the URL (and secret)
        logger.warning(
            "GA4 purchase failed (%s): transaction %s",
            type(exc).__name__, transaction_id,
        )
        return False
