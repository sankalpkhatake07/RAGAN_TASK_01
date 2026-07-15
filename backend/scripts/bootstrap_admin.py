"""Operational CLI to bootstrap the first `platform_admin` account
(RC-1 Phase 5, `docs/SECURITY.md`).

Deliberately a CLI, not a REST endpoint — this repository exposes no
public "create the first admin" route, and this script does not add
one. Run it once per deployment, directly against the target database,
under the same operational trust boundary Alembic migrations already
run under (a deploy pipeline step or an operator's own shell, never a
route a client can reach).

Usage:
    BOOTSTRAP_ADMIN_EMAIL=admin@example.com \\
    BOOTSTRAP_ADMIN_DISPLAY_NAME="Platform Admin" \\
        python -m scripts.bootstrap_admin

The password is never accepted as a CLI argument (arguments are visible
in `ps`/shell history) — it is read from the `BOOTSTRAP_ADMIN_PASSWORD`
environment variable if set (e.g. injected by a deploy pipeline's secret
store), or otherwise prompted interactively via `getpass` (never echoed,
never logged). `--tenant-id` selects an institutional tenant; omitted
means a direct-consumer, platform-level admin (`tenant_id=None`).

Idempotent: re-running against an existing email either grants the
missing `platform_admin` role or is a pure no-op if that account already
has it. Exit code 0 on success (created or already-bootstrapped), 1 on
any validation/policy failure — the password itself is never printed in
either case.
"""

import argparse
import asyncio
import getpass
import os
import sys
from uuid import UUID

from app.core.config import get_settings
from app.core.logging import get_logger
from app.domain.exceptions import ConflictError, ValidationError
from app.infrastructure.db.session import create_engine, create_session_factory
from app.modules.identity.application.dtos import BootstrapAdminRequest
from app.modules.identity.application.use_cases.bootstrap_admin_use_case import (
    BootstrapAdminUseCase,
)
from app.modules.identity.domain.exceptions import RoleNotFoundError
from app.modules.identity.infrastructure.password_hasher import Argon2idPasswordHasher
from app.modules.identity.infrastructure.unit_of_work import IdentityUnitOfWork

logger = get_logger(__name__)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Bootstrap the first platform_admin account for this deployment."
    )
    parser.add_argument(
        "--email",
        default=os.environ.get("BOOTSTRAP_ADMIN_EMAIL"),
        help="Admin email (or set BOOTSTRAP_ADMIN_EMAIL).",
    )
    parser.add_argument(
        "--display-name",
        default=os.environ.get("BOOTSTRAP_ADMIN_DISPLAY_NAME", "Platform Admin"),
        help="Admin display name (or set BOOTSTRAP_ADMIN_DISPLAY_NAME).",
    )
    parser.add_argument(
        "--tenant-id",
        default=os.environ.get("BOOTSTRAP_ADMIN_TENANT_ID"),
        help="Tenant UUID for an institutional admin; omit for a "
        "platform-level (tenant_id=None) admin.",
    )
    return parser.parse_args()


async def _run() -> int:
    args = _parse_args()

    if not args.email:
        print("error: --email (or BOOTSTRAP_ADMIN_EMAIL) is required", file=sys.stderr)
        return 1

    tenant_id = UUID(args.tenant_id) if args.tenant_id else None

    password = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD")
    if not password:
        password = getpass.getpass("Admin password (never echoed or logged): ")
        confirm = getpass.getpass("Confirm password: ")
        if password != confirm:
            print("error: passwords do not match", file=sys.stderr)
            return 1

    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    uow = IdentityUnitOfWork(session_factory)
    use_case = BootstrapAdminUseCase(
        uow,
        Argon2idPasswordHasher(),
        password_min_length=settings.password_min_length,
    )

    try:
        result = await use_case.execute(
            BootstrapAdminRequest(
                email=args.email,
                password=password,
                display_name=args.display_name,
                tenant_id=tenant_id,
            )
        )
    except (ValidationError, ConflictError, RoleNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:
        await engine.dispose()

    if result.user_created:
        logger.info("bootstrap_admin_created", user_id=str(result.user_id))
        print(f"Created platform_admin account: user_id={result.user_id}")
    elif result.role_granted:
        logger.info("bootstrap_admin_role_granted", user_id=str(result.user_id))
        print(f"Granted platform_admin to existing account: user_id={result.user_id}")
    else:
        logger.info("bootstrap_admin_already_bootstrapped", user_id=str(result.user_id))
        print(f"Account already has platform_admin: user_id={result.user_id}")
    return 0


def main() -> None:
    sys.exit(asyncio.run(_run()))


if __name__ == "__main__":
    main()
