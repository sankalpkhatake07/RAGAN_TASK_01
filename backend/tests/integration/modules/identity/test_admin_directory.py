"""End-to-end User Management + Role Management tests (Milestone 12)
against the real HTTP API and a real Postgres — no mocks."""


async def test_list_users_requires_permission(app_client) -> None:  # noqa: ANN001
    await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "directory-student@example.com",
            "password": "a-very-secure-password-123",
            "display_name": "Student",
        },
    )
    login = await app_client.post(
        "/api/v1/auth/login",
        json={"email": "directory-student@example.com", "password": "a-very-secure-password-123"},
    )
    headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    response = await app_client.get("/api/v1/admin/users", headers=headers)
    assert response.status_code == 403


async def test_list_users_returns_registered_users(
    app_client,
    platform_admin_headers,  # noqa: ANN001
) -> None:
    await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "directory-listed@example.com",
            "password": "a-very-secure-password-123",
            "display_name": "Listed Student",
        },
    )

    response = await app_client.get("/api/v1/admin/users", headers=platform_admin_headers)
    assert response.status_code == 200
    emails = [u["email"] for u in response.json()["data"]]
    assert "directory-listed@example.com" in emails


async def test_list_roles_returns_seeded_roles(
    app_client,
    platform_admin_headers,  # noqa: ANN001
) -> None:
    response = await app_client.get("/api/v1/admin/roles", headers=platform_admin_headers)
    assert response.status_code == 200
    names = {r["name"] for r in response.json()["data"]}
    assert "student" in names
    assert "platform_admin" in names
    assert "content_admin" in names
