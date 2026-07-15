"""Entity and correlation identifier generation.

Every entity ID and correlation ID in the system is a UUID (DATABASE.md
§2 uses `uuid` primary keys throughout); this module is the single place
that decides the generation strategy, so switching UUID versions later is
a one-line change.
"""

from uuid import UUID, uuid4


def generate_entity_id() -> UUID:
    """Generate a new random (v4) UUID for a domain entity's primary key."""

    return uuid4()
