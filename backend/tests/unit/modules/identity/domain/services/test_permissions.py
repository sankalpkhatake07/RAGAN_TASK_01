"""Unit tests for the permission registry and role-hierarchy resolution."""

from app.modules.identity.domain.enums import RoleName
from app.modules.identity.domain.services.permissions import (
    ROLE_PERMISSIONS,
    Permission,
    permissions_for_roles,
)


def test_platform_admin_has_iam_roles_manage() -> None:
    assert Permission.IAM_ROLES_MANAGE in ROLE_PERMISSIONS[RoleName.PLATFORM_ADMIN]


def test_student_has_no_elevated_permissions() -> None:
    assert ROLE_PERMISSIONS[RoleName.STUDENT] == frozenset()


def test_platform_admin_inherits_support_and_content_admin_permissions() -> None:
    # Hierarchy is expressed as explicit inheritance, not a numeric rank —
    # this proves platform_admin's set is a superset of both roles it
    # inherits from, even though both are currently empty in practice.
    platform_admin_permissions = ROLE_PERMISSIONS[RoleName.PLATFORM_ADMIN]
    assert ROLE_PERMISSIONS[RoleName.SUPPORT_AGENT] <= platform_admin_permissions
    assert ROLE_PERMISSIONS[RoleName.CONTENT_ADMIN] <= platform_admin_permissions


def test_system_worker_does_not_inherit_from_platform_admin() -> None:
    # Distinct trust axis, not "below" platform_admin in a hierarchy.
    assert ROLE_PERMISSIONS[RoleName.SYSTEM_WORKER] == frozenset()


def test_permissions_for_roles_resolves_union() -> None:
    resolved = permissions_for_roles(frozenset({RoleName.PLATFORM_ADMIN.value}))
    assert Permission.IAM_ROLES_MANAGE in resolved


def test_permissions_for_roles_ignores_unknown_role_names() -> None:
    resolved = permissions_for_roles(frozenset({"not-a-real-role"}))
    assert resolved == frozenset()


def test_permissions_for_roles_empty_input_returns_empty() -> None:
    assert permissions_for_roles(frozenset()) == frozenset()
