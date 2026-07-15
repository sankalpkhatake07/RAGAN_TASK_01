"""SQLAlchemy repository implementing `FeatureFlagRepositoryPort`.

Loads and saves a `FeatureFlag` aggregate together with its `assignments`
child rows as a single unit (CODING_STANDARDS.md §14 — one repository per
aggregate root; see `app.modules.feature_flags.domain.entities` for the
DDD rationale).
"""

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.infrastructure.db.repository import BaseSQLAlchemyRepository
from app.modules.feature_flags.domain.entities import FeatureFlag, FlagAssignment
from app.modules.feature_flags.domain.ports.repositories import FeatureFlagRepositoryPort
from app.modules.feature_flags.infrastructure.models import (
    FeatureFlagAssignmentModel,
    FeatureFlagModel,
)


class FeatureFlagRepository(
    BaseSQLAlchemyRepository[FeatureFlag, FeatureFlagModel], FeatureFlagRepositoryPort
):
    model_type = FeatureFlagModel

    def _to_entity(self, model: FeatureFlagModel) -> FeatureFlag:
        return FeatureFlag(
            id=model.id,
            key=model.key,
            description=model.description,
            default_enabled=model.default_enabled,
            assignments=[
                FlagAssignment(targeting_key=a.targeting_key, enabled=a.enabled)
                for a in model.assignments
            ],
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def _to_model(self, entity: FeatureFlag) -> FeatureFlagModel:
        return FeatureFlagModel(
            id=entity.id,
            key=entity.key,
            description=entity.description,
            default_enabled=entity.default_enabled,
        )

    async def add(self, entity: FeatureFlag) -> FeatureFlag:
        # Mirrors `app.modules.identity.infrastructure.repositories.
        # UserRepository.add()`'s established fix: a bare post-flush
        # access of a lazy relationship (`model.assignments`) raises
        # `sqlalchemy.exc.MissingGreenlet` under `AsyncSession` regardless
        # of the relationship's configured `lazy` strategy. A freshly
        # registered flag has exactly the assignments already on the
        # input entity, so returning it directly avoids ever touching
        # that relationship for this path.
        model = self._to_model(entity)
        self._session.add(model)
        for assignment in entity.assignments:
            self._session.add(
                FeatureFlagAssignmentModel(
                    flag_id=model.id,
                    targeting_key=assignment.targeting_key,
                    enabled=assignment.enabled,
                )
            )
        await self._session.flush()
        return entity

    async def get_by_key(self, key: str) -> FeatureFlag | None:
        result = await self._session.execute(
            select(FeatureFlagModel)
            .where(FeatureFlagModel.key == key)
            .options(selectinload(FeatureFlagModel.assignments))
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def list_all(self) -> list[FeatureFlag]:
        result = await self._session.execute(
            select(FeatureFlagModel).options(selectinload(FeatureFlagModel.assignments))
        )
        return [self._to_entity(model) for model in result.scalars().all()]

    async def save(self, entity: FeatureFlag) -> None:
        """Persist mutations to an already-tracked flag: description,
        default, and a full diff of its assignment list (added, changed,
        removed) — all within the caller's existing transaction."""

        model = await self._session.get(
            FeatureFlagModel,
            entity.id,
            options=[selectinload(FeatureFlagModel.assignments)],
        )
        if model is None:
            return

        model.description = entity.description
        model.default_enabled = entity.default_enabled

        existing_by_key = {a.targeting_key: a for a in model.assignments}
        desired_keys = {a.targeting_key for a in entity.assignments}

        for existing_assignment in list(model.assignments):
            if existing_assignment.targeting_key not in desired_keys:
                model.assignments.remove(existing_assignment)

        for assignment in entity.assignments:
            existing_row = existing_by_key.get(assignment.targeting_key)
            if existing_row is not None:
                existing_row.enabled = assignment.enabled
            else:
                model.assignments.append(
                    FeatureFlagAssignmentModel(
                        flag_id=model.id,
                        targeting_key=assignment.targeting_key,
                        enabled=assignment.enabled,
                    )
                )

        await self._session.flush()
