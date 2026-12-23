from datetime import datetime, timedelta, timezone

from app.auth.security import hash_token, verify_password
from app.models.auth import AuthSession, EmailVerificationToken
from app.models.subscriber import Subscriber


def _register_payload(
    email="reader@example.com",
    full_name="Priya Nair",
    password="Password123",
    confirm="Password123",
):
    return {
        "full_name": full_name,
        "email": email,
        "password": password,
        "password_confirmation": confirm,
        "categories": ["Technology", "Indian News"],
        "delivery_frequency": "daily",
        "consent": True,
    }


def test_registration_validation_and_argon2_hashing(client, db_session):
    # Weak password + whitespace name + mismatch
    bad_resp = client.post(
        "/api/v1/subscribers/register",
        json=_register_payload(full_name="   ", password="weak", confirm="other"),
    )
    assert bad_resp.status_code == 422

    # Valid registration
    ok_resp = client.post(
        "/api/v1/subscribers/register",
        json=_register_payload(email="  Priya@Example.com  "),
    )
    assert ok_resp.status_code == 201
    data = ok_resp.json()
    assert data["email"] == "priya@example.com"
    assert data["verification_email_sent"] is True

    sub = db_session.query(Subscriber).filter(Subscriber.email == "priya@example.com").first()
    assert sub is not None
    assert sub.is_verified is False
    assert sub.password_hash.startswith("$argon2id$")
    assert verify_password("Password123", sub.password_hash)

    # Re-registering while unverified updates existing record without duplicating
    rereg = client.post(
        "/api/v1/subscribers/register",
        json=_register_payload(email="priya@example.com", full_name="Priya K. Nair"),
    )
    assert rereg.status_code == 201
    assert db_session.query(Subscriber).filter(Subscriber.email == "priya@example.com").count() == 1


def test_email_verification_token_lifecycle_and_duplicate_verified_registration(client, db_session):
    client.post("/api/v1/subscribers/register", json=_register_payload())
    sub = db_session.query(Subscriber).filter(Subscriber.email == "reader@example.com").first()

    # Invalid token fails
    invalid = client.post("/api/v1/subscribers/verify", json={"token": "invalid-token-12345"})
    assert invalid.status_code == 400

    # Expired token fails
    expired_raw = "expired-raw-token-value-12345"
    db_session.add(
        EmailVerificationToken(
            subscriber_id=sub.id,
            token_hash=hash_token(expired_raw),
            expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
        )
    )
    db_session.commit()
    expired_resp = client.post("/api/v1/subscribers/verify", json={"token": expired_raw})
    assert expired_resp.status_code == 400

    # Valid token succeeds once and cannot be reused
    valid_raw = "valid-raw-token-value-12345"
    db_session.add(
        EmailVerificationToken(
            subscriber_id=sub.id,
            token_hash=hash_token(valid_raw),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=2),
        )
    )
    db_session.commit()

    verify_ok = client.post("/api/v1/subscribers/verify", json={"token": valid_raw})
    assert verify_ok.status_code == 200

    reuse = client.post("/api/v1/subscribers/verify", json={"token": valid_raw})
    assert reuse.status_code == 400

    # Registering again after verified returns 409 conflict
    dup = client.post("/api/v1/subscribers/register", json=_register_payload())
    assert dup.status_code == 409


def test_auth_session_csrf_preferences_and_unsubscribe(client, db_session):
    client.post("/api/v1/subscribers/register", json=_register_payload())

    # Unverified login blocked
    unverified_login = client.post(
        "/api/v1/auth/login",
        json={"email": "reader@example.com", "password": "Password123"},
    )
    assert unverified_login.status_code == 403

    # Verify subscriber directly for session tests
    sub = db_session.query(Subscriber).filter(Subscriber.email == "reader@example.com").first()
    sub.is_verified = True
    db_session.commit()

    # Wrong password rejected
    wrong_pw = client.post(
        "/api/v1/auth/login",
        json={"email": "reader@example.com", "password": "WrongPassword1"},
    )
    assert wrong_pw.status_code == 401

    # Valid login sets session and CSRF cookies
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "reader@example.com", "password": "Password123"},
    )
    assert login_resp.status_code == 200
    assert "smartnews_session" in client.cookies
    assert "smartnews_csrf" in client.cookies

    me_resp = client.get("/api/v1/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "reader@example.com"

    # PUT without CSRF token fails with 403
    no_csrf = client.put(
        "/api/v1/subscribers/preferences",
        json={
            "full_name": "Priya Updated",
            "categories": ["Science"],
            "delivery_frequency": "weekly",
            "preferred_delivery_time": "07:00",
            "timezone": "Asia/Kolkata",
        },
    )
    assert no_csrf.status_code == 403

    # PUT with CSRF token updates preferences
    csrf_token = client.cookies.get("smartnews_csrf")
    update_resp = client.put(
        "/api/v1/subscribers/preferences",
        headers={"X-CSRF-Token": csrf_token},
        json={
            "full_name": "Priya Updated",
            "categories": ["Science", "World News"],
            "delivery_frequency": "weekly",
            "preferred_delivery_time": "07:00",
            "timezone": "Asia/Kolkata",
        },
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["delivery_frequency"] == "weekly"
    assert set(update_resp.json()["categories"]) == {"Science", "World News"}

    # Expired session is rejected
    auth_sess = db_session.query(AuthSession).filter(AuthSession.subscriber_id == sub.id).first()
    auth_sess.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    db_session.commit()
    expired_me = client.get("/api/v1/auth/me")
    assert expired_me.status_code == 401

    # Unsubscribe confirmation and POST completion
    from app.services.subscriber_service import SubscriberService

    unsub_url = SubscriberService.build_unsubscribe_url(sub.id)
    token = unsub_url.split("token=")[1]

    preview = client.get("/api/v1/subscribers/unsubscribe", params={"token": token})
    assert preview.status_code == 200
    assert preview.json()["valid"] is True
    assert preview.json()["already_unsubscribed"] is False

    confirm = client.post("/api/v1/subscribers/unsubscribe", json={"token": token})
    assert confirm.status_code == 200
    db_session.refresh(sub)
    assert sub.is_active is False
