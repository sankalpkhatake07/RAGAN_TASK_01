"""Rate limiting: port + default adapter.

Per the Milestone 1 scope, only the mechanism is implemented here — the
per-tier policy (SECURITY.md §4: guest < free < paid < institutional) is
business/config logic added by the Identity & Access module. The default
adapter is a genuinely functional in-memory sliding-window limiter, not a
stub; it is explicitly documented as single-process only (see
`in_memory_rate_limiter.py`) and swappable for a Redis-backed adapter
behind the same port without touching call sites.
"""
