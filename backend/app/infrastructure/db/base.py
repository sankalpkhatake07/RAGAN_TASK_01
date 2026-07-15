"""SQLAlchemy declarative base and naming convention.

A fixed naming convention for constraints/indexes is required so Alembic
autogenerate produces stable, predictable migration names across
environments (DATABASE.md §8 migration strategy) instead of
dialect-generated names that differ run to run.
"""

from datetime import datetime

from sqlalchemy import DateTime, MetaData
from sqlalchemy.orm import DeclarativeBase

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Declarative base shared by every ORM model in every future module.

    `type_annotation_map` makes every bare `Mapped[datetime]` column
    timezone-aware (`timestamptz`) by default, matching DATABASE.md §2's
    `timestamptz` columns throughout — without this, SQLAlchemy infers a
    naive `DateTime` for a plain `Mapped[datetime]` annotation, which
    asyncpg rejects when binding a timezone-aware Python `datetime`
    (every domain entity's timestamps are timezone-aware,
    `app.shared.utils.datetime_utils.utc_now`) against a `timestamptz`
    column: `DataError: can't subtract offset-naive and offset-aware
    datetimes`. A model can still opt out with an explicit
    `mapped_column(DateTime(timezone=False))` if a genuine use case for a
    naive timestamp ever arises, but none should by default.
    """

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = {datetime: DateTime(timezone=True)}
