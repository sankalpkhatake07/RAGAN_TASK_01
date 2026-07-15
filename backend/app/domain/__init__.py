"""Domain layer: entities, value objects, domain services, and ports.

Per ARCHITECTURE.md §1, this package has zero knowledge of FastAPI,
SQLAlchemy, or any vendor SDK — those are injected via the ports defined in
`app.domain.ports` and implemented in `app.infrastructure`.
"""
