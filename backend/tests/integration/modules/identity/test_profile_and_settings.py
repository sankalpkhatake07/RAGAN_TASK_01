"""End-to-end Profile + Settings tests (Milestone 12, Student Features)
against the real HTTP API and a real Postgres — no mocks."""


async def _register_and_login(app_client, email: str) -> dict[str, str]:  # noqa: ANN001
    await app_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "a-very-secure-password-123", "display_name": "Student"},
    )
    login = await app_client.post(
        "/api/v1/auth/login", json={"email": email, "password": "a-very-secure-password-123"}
    )
    return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}


async def test_get_and_update_profile(app_client) -> None:  # noqa: ANN001
    headers = await _register_and_login(app_client, "profile-test@example.com")

    me = await app_client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["data"]["display_name"] == "Student"
    assert me.json()["data"]["preferences"] == {}

    updated = await app_client.put(
        "/api/v1/auth/me", json={"display_name": "Updated Name"}, headers=headers
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["display_name"] == "Updated Name"

    me_after = await app_client.get("/api/v1/auth/me", headers=headers)
    assert me_after.json()["data"]["display_name"] == "Updated Name"


async def test_get_and_update_settings(app_client) -> None:  # noqa: ANN001
    headers = await _register_and_login(app_client, "settings-test@example.com")

    settings = await app_client.get("/api/v1/auth/me/settings", headers=headers)
    assert settings.status_code == 200
    assert settings.json()["data"]["preferences"] == {}

    updated = await app_client.put(
        "/api/v1/auth/me/settings",
        json={"preferences": {"grade_level": "10", "response_format": "markdown"}},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["preferences"]["grade_level"] == "10"

    merged = await app_client.put(
        "/api/v1/auth/me/settings",
        json={"preferences": {"notifications_enabled": True}},
        headers=headers,
    )
    assert merged.json()["data"]["preferences"]["grade_level"] == "10"
    assert merged.json()["data"]["preferences"]["notifications_enabled"] is True


async def test_profile_and_settings_require_authentication(app_client) -> None:  # noqa: ANN001
    response = await app_client.get("/api/v1/auth/me/settings")
    assert response.status_code == 401
