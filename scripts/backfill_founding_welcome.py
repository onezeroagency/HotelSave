"""One-off backfill: send the Founding Member welcome email to a pro user who
upgraded before the welcome email existed (e.g. the first live purchase).

Dry-run by default — it only prints what it WOULD do. Pass --send to actually
deliver. Refuses to double-send: a user whose welcome_sent_at is already set is
skipped, and the flag is set only after send_email reports success, exactly
like the webhook path.

Usage (from the repo root, with DATABASE_URL pointing at the target database):
    python -m scripts.backfill_founding_welcome --user-id 4          # dry run
    python -m scripts.backfill_founding_welcome --user-id 4 --send   # real send
"""

import argparse
from datetime import datetime, timezone

from app import models
from app.database import SessionLocal
from app.services import mailer


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user-id", type=int, required=True)
    parser.add_argument(
        "--send", action="store_true",
        help="actually send; without this flag the script only reports",
    )
    args = parser.parse_args()

    db = SessionLocal()
    try:
        user = db.get(models.User, args.user_id)
        if user is None:
            print(f"REFUSED: no user with id {args.user_id}")
            return 1
        if not user.is_pro:
            print(f"REFUSED: user {user.id} ({user.email}) is not pro "
                  f"(plan_status={user.plan_status})")
            return 1
        if user.welcome_sent_at is not None:
            print(f"REFUSED: welcome already sent to {user.email} "
                  f"at {user.welcome_sent_at.isoformat()}")
            return 1

        subject, html, text = mailer.founding_welcome_email()
        if not args.send:
            print(f"DRY RUN: would send '{subject}' to {user.email} "
                  f"(user {user.id}, plan {user.plan_status}). "
                  "Re-run with --send to deliver.")
            return 0

        if mailer.send_email(user.email, subject, html, text):
            user.welcome_sent_at = datetime.now(timezone.utc)
            db.commit()
            print(f"SENT to {user.email}; welcome_sent_at set.")
            return 0
        print(f"FAILED: send_email returned False for {user.email}; "
              "welcome_sent_at left null so a retry can complete it.")
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
