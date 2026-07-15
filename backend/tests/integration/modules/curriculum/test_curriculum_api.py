"""End-to-end Curriculum Management + Content Approval tests against the
real HTTP API and a real Postgres — no mocks (CODING_STANDARDS.md §8)."""


async def test_create_subject_then_chapter_then_topic(
    app_client,
    platform_admin_headers,  # noqa: ANN001
) -> None:
    subject = await app_client.post(
        "/api/v1/admin/curriculum/nodes",
        json={"node_type": "subject", "name": "Mathematics"},
        headers=platform_admin_headers,
    )
    assert subject.status_code == 201
    subject_id = subject.json()["data"]["id"]

    chapter = await app_client.post(
        "/api/v1/admin/curriculum/nodes",
        json={"node_type": "chapter", "parent_id": subject_id, "name": "Algebra"},
        headers=platform_admin_headers,
    )
    assert chapter.status_code == 201
    chapter_id = chapter.json()["data"]["id"]

    topic = await app_client.post(
        "/api/v1/admin/curriculum/nodes",
        json={"node_type": "topic", "parent_id": chapter_id, "name": "Quadratic Equations"},
        headers=platform_admin_headers,
    )
    assert topic.status_code == 201

    children = await app_client.get(
        "/api/v1/admin/curriculum/nodes",
        params={"parent_id": subject_id},
        headers=platform_admin_headers,
    )
    assert children.status_code == 200
    assert len(children.json()["data"]) == 1
    assert children.json()["data"][0]["name"] == "Algebra"


async def test_chapter_without_subject_parent_is_rejected(
    app_client,
    platform_admin_headers,  # noqa: ANN001
) -> None:
    response = await app_client.post(
        "/api/v1/admin/curriculum/nodes",
        json={"node_type": "chapter", "name": "Orphan Chapter"},
        headers=platform_admin_headers,
    )
    assert response.status_code == 422


async def test_delete_node_with_children_is_rejected(
    app_client,
    platform_admin_headers,  # noqa: ANN001
) -> None:
    subject = await app_client.post(
        "/api/v1/admin/curriculum/nodes",
        json={"node_type": "subject", "name": "Physics"},
        headers=platform_admin_headers,
    )
    subject_id = subject.json()["data"]["id"]
    await app_client.post(
        "/api/v1/admin/curriculum/nodes",
        json={"node_type": "chapter", "parent_id": subject_id, "name": "Mechanics"},
        headers=platform_admin_headers,
    )

    response = await app_client.delete(
        f"/api/v1/admin/curriculum/nodes/{subject_id}", headers=platform_admin_headers
    )
    assert response.status_code == 409


async def test_curriculum_requires_permission(app_client) -> None:  # noqa: ANN001
    await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "curriculum-student@example.com",
            "password": "a-very-secure-password-123",
            "display_name": "Student",
        },
    )
    login = await app_client.post(
        "/api/v1/auth/login",
        json={"email": "curriculum-student@example.com", "password": "a-very-secure-password-123"},
    )
    headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    response = await app_client.get("/api/v1/admin/curriculum/nodes", headers=headers)
    assert response.status_code == 403


async def test_flagged_feedback_lists_down_rated_feedback(
    app_client,
    platform_admin_headers,  # noqa: ANN001
) -> None:
    response = await app_client.get(
        "/api/v1/admin/content-approval/flagged-feedback", headers=platform_admin_headers
    )
    assert response.status_code == 200
    assert isinstance(response.json()["data"], list)
