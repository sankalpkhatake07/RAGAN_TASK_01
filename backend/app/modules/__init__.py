"""Business modules. Each owns its own `api/application/domain/infrastructure`
sublayers (CODING_STANDARDS.md §3) and communicates with other modules only
through published application-service interfaces or async events, never by
importing another module's internals (ARCHITECTURE.md §2)."""
