import argparse
import getpass
import sys

from app.auth.security import check_password_strength, hash_password
from app.config import get_settings
from app.database.seed import ensure_default_categories
from app.database.session import SessionLocal
from app.models.subscriber import (
    Subscriber,
    SubscriberDeliverySetting,
    SubscriberPreference,
)


def create_admin_user(email: str, full_name: str, password: str) -> Subscriber:
    strength_error = check_password_strength(password)
    if strength_error:
        raise ValueError(strength_error)

    normalized_email = email.strip().lower()
    cleaned_name = full_name.strip()
    if len(cleaned_name) < 2:
        raise ValueError("Full name must be at least 2 characters.")

    db = SessionLocal()
    try:
        cat_map = ensure_default_categories(db)
        subscriber = (
            db.query(Subscriber)
            .filter(Subscriber.email == normalized_email)
            .first()
        )
        if subscriber:
            subscriber.full_name = cleaned_name
            subscriber.password_hash = hash_password(password)
            subscriber.is_verified = True
            subscriber.is_active = True
            subscriber.is_admin = True
        else:
            subscriber = Subscriber(
                full_name=cleaned_name,
                email=normalized_email,
                password_hash=hash_password(password),
                is_verified=True,
                is_active=True,
                is_admin=True,
            )
            db.add(subscriber)
            db.flush()
            db.add(
                SubscriberDeliverySetting(
                    subscriber_id=subscriber.id,
                    delivery_frequency="daily",
                    preferred_delivery_time="06:30",
                    timezone=get_settings().timezone,
                )
            )
            tech_cat = cat_map.get("Technology")
            if tech_cat:
                db.add(
                    SubscriberPreference(
                        subscriber_id=subscriber.id,
                        category_id=tech_cat.id,
                    )
                )
        db.commit()
        db.refresh(subscriber)
        return subscriber
    finally:
        db.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Create or promote a SmartNews administrator account."
    )
    parser.add_argument("--email", required=True, help="Admin email address")
    parser.add_argument("--name", required=True, help="Admin full name")
    parser.add_argument(
        "--password",
        default=None,
        help="Admin password (omit to enter securely via prompt)",
    )
    args = parser.parse_args()

    password = args.password or getpass.getpass("Admin password: ")
    try:
        admin = create_admin_user(args.email, args.name, password)
        print(f"Administrator account ready: {admin.email} (id={admin.id})")
        return 0
    except Exception as exc:
        print(f"Error creating admin: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
