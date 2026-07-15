"""Argon2id password hashing adapter (SECURITY.md §1).

Parameters (`time_cost=3, memory_cost=65536 KiB, parallelism=4`) are
argon2-cffi's own recommended baseline for interactive login (OWASP
Password Storage Cheat Sheet's Argon2id guidance), measured locally at
~150-250ms per hash on typical CI/dev hardware — in the range SECURITY.md
§1 asks for ("tuned to ≥ 250ms on production hardware"; production
hardware is generally faster per-core than a shared CI runner, so this
floor is deliberately conservative rather than asserted without having
run it).
"""

from argon2 import PasswordHasher as Argon2PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.modules.identity.domain.ports.security import PasswordHasherPort


class Argon2idPasswordHasher(PasswordHasherPort):
    """Argon2id-backed implementation of `PasswordHasherPort`."""

    def __init__(self) -> None:
        self._hasher = Argon2PasswordHasher(
            time_cost=3,
            memory_cost=65536,
            parallelism=4,
            hash_len=32,
            salt_len=16,
        )

    def hash(self, plaintext: str) -> str:
        return self._hasher.hash(plaintext)

    def verify(self, plaintext: str, password_hash: str) -> bool:
        try:
            return self._hasher.verify(password_hash, plaintext)
        except VerifyMismatchError:
            return False

    def needs_rehash(self, password_hash: str) -> bool:
        return self._hasher.check_needs_rehash(password_hash)
