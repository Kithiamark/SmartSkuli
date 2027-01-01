import pytest
from cryptography.fernet import Fernet
from httpx import AsyncClient

from app.core.config import get_settings
from app.core.encryption import CredentialEncryptionError, decrypt_secret, encrypt_secret
from app.modules.auth.models import User


async def _login(client: AsyncClient, email: str, password: str) -> dict:
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()


async def test_health_check(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["app"] == "SmartSkuli"


async def test_login_refresh_rotation_and_logout(
    client: AsyncClient,
    platform_admin: User,
) -> None:
    # Bad password rejected
    bad = await client.post(
        "/api/v1/auth/login",
        json={"email": platform_admin.email, "password": "wrong-password"},
    )
    assert bad.status_code == 401

    # Valid login issues access token + refresh cookie
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": platform_admin.email, "password": "SuperSecret123!"},
    )
    assert login_resp.status_code == 200
    data = login_resp.json()
    assert data["access_token"]
    assert data["user"]["email"] == platform_admin.email
    cookie_name = get_settings().refresh_cookie_name
    first_refresh_cookie = login_resp.cookies.get(cookie_name)
    assert first_refresh_cookie

    # Refresh rotates the cookie and returns a new access token
    refresh_resp = await client.post("/api/v1/auth/refresh")
    assert refresh_resp.status_code == 200
    second_refresh_cookie = refresh_resp.cookies.get(cookie_name)
    assert second_refresh_cookie
    assert second_refresh_cookie != first_refresh_cookie

    # Replaying the old rotated refresh token is rejected
    client.cookies.set(cookie_name, first_refresh_cookie)
    replay_resp = await client.post("/api/v1/auth/refresh")
    assert replay_resp.status_code == 401

    # Logout revokes the active refresh token
    client.cookies.set(cookie_name, second_refresh_cookie)
    logout_resp = await client.post("/api/v1/auth/logout")
    assert logout_resp.status_code == 204

    client.cookies.set(cookie_name, second_refresh_cookie)
    after_logout = await client.post("/api/v1/auth/refresh")
    assert after_logout.status_code == 401


async def test_multi_school_onboarding_switcher_and_tenant_isolation(
    client: AsyncClient,
    platform_admin: User,
) -> None:
    admin_auth = await _login(client, platform_admin.email, "SuperSecret123!")
    admin_headers = {"Authorization": f"Bearer {admin_auth['access_token']}"}

    # Platform admin onboards School A (CBC) with initial school_admin Amina
    school_a_resp = await client.post(
        "/api/v1/platform/schools",
        headers=admin_headers,
        json={
            "name": "Greenhills Academy",
            "slug": "greenhills-academy",
            "curriculum_preset": "cbc",
            "initial_admin": {
                "email": "amina@greenhills.ac.ke",
                "full_name": "Amina Ochieng",
                "password": "Password123!",
            },
        },
    )
    assert school_a_resp.status_code == 201, school_a_resp.text
    school_a_id = school_a_resp.json()["school"]["id"]

    # Platform admin onboards School B (8-4-4) with initial school_admin Brian
    school_b_resp = await client.post(
        "/api/v1/platform/schools",
        headers=admin_headers,
        json={
            "name": "St. Joseph's High",
            "slug": "st-josephs-high",
            "curriculum_preset": "844",
            "initial_admin": {
                "email": "brian@stjosephs.ac.ke",
                "full_name": "Brian Kamau",
                "password": "Password123!",
            },
        },
    )
    assert school_b_resp.status_code == 201, school_b_resp.text
    school_b_id = school_b_resp.json()["school"]["id"]

    # Brian logs in and adds Amina as a TEACHER at School B (same global account!)
    brian_auth = await _login(client, "brian@stjosephs.ac.ke", "Password123!")
    brian_b_headers = {
        "Authorization": f"Bearer {brian_auth['access_token']}",
        "X-School-Id": school_b_id,
    }
    add_res = await client.post(
        "/api/v1/schools/members",
        headers=brian_b_headers,
        json={
            "email": "amina@greenhills.ac.ke",
            "full_name": "Amina Ochieng",
            "password": "UnusedBecauseUserExists123!",
            "role": "teacher",
        },
    )
    assert add_res.status_code == 201, add_res.text

    # Brian CANNOT access School A (tenant isolation!)
    brian_attack_a = await client.get(
        "/api/v1/schools/current",
        headers={
            "Authorization": f"Bearer {brian_auth['access_token']}",
            "X-School-Id": school_a_id,
        },
    )
    assert brian_attack_a.status_code == 403

    # Brian CANNOT access Platform SuperAdmin routes
    brian_platform = await client.get(
        "/api/v1/platform/schools",
        headers={"Authorization": f"Bearer {brian_auth['access_token']}"},
    )
    assert brian_platform.status_code == 403

    # Missing X-School-Id header is rejected with 400
    missing_header = await client.get(
        "/api/v1/schools/current",
        headers={"Authorization": f"Bearer {brian_auth['access_token']}"},
    )
    assert missing_header.status_code == 400

    # Amina logs in -> sees BOTH schools in /auth/me with different roles
    amina_auth = await _login(client, "amina@greenhills.ac.ke", "Password123!")
    amina_headers = {"Authorization": f"Bearer {amina_auth['access_token']}"}
    me_resp = await client.get("/api/v1/auth/me", headers=amina_headers)
    assert me_resp.status_code == 200
    memberships = {m["school_id"]: m["role"] for m in me_resp.json()["memberships"]}
    assert memberships == {school_a_id: "school_admin", school_b_id: "teacher"}

    # In School A (school_admin), Amina CAN list School A members (and only sees School A members)
    a_members = await client.get(
        "/api/v1/schools/members",
        headers={**amina_headers, "X-School-Id": school_a_id},
    )
    assert a_members.status_code == 200
    assert [m["email"] for m in a_members.json()] == ["amina@greenhills.ac.ke"]

    # In School B (teacher), Amina CAN view /schools/current, but gets 403 on /schools/members
    b_current = await client.get(
        "/api/v1/schools/current",
        headers={**amina_headers, "X-School-Id": school_b_id},
    )
    assert b_current.status_code == 200
    assert b_current.json()["role"] == "teacher"

    b_members_forbidden = await client.get(
        "/api/v1/schools/members",
        headers={**amina_headers, "X-School-Id": school_b_id},
    )
    assert b_members_forbidden.status_code == 403


def test_credential_encryption_roundtrip(monkeypatch: pytest.MonkeyPatch) -> None:
    test_key = Fernet.generate_key().decode("utf-8")
    monkeypatch.setattr(get_settings(), "credentials_encryption_key", test_key)

    secret = "daraja_consumer_secret_987654"
    encrypted = encrypt_secret(secret)
    assert encrypted != secret
    assert decrypt_secret(encrypted) == secret

    with pytest.raises(CredentialEncryptionError):
        decrypt_secret("not-valid-fernet-ciphertext")
