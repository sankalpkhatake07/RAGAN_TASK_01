"""Ports (interfaces) that application services depend on.

Concrete adapters implementing these live in `app.infrastructure`
(ARCHITECTURE.md §5). Application/domain code never imports an adapter
directly (CODING_STANDARDS.md §26 anti-pattern).
"""
