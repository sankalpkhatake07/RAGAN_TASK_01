from app.infrastructure.db.uow import SqlAlchemyUnitOfWork
from app.modules.background_jobs.infrastructure.repositories import DeadLetterEntryRepository


class BackgroundJobsUnitOfWork(SqlAlchemyUnitOfWork):
    @property
    def dead_letters(self) -> DeadLetterEntryRepository:
        return DeadLetterEntryRepository(self.session)
