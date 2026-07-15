"""Feature flag port.

Per ARCHITECTURE.md §14, flag checks go through a single port injected
like any other dependency (CODING_STANDARDS.md §4a) — never a direct call
to a flag provider's SDK from application/domain code. No concrete adapter
was wired in Milestone 1 (no business module read a flag yet); Milestone 3
(`app.modules.feature_flags`) provides the first one, `RedisFeatureFlagAdapter`.
"""

from abc import ABC, abstractmethod


class FeatureFlagPort(ABC):
    """Evaluates a feature flag for a given targeting context."""

    @abstractmethod
    async def is_enabled(
        self,
        flag_key: str,
        *,
        default: bool = False,
        targeting_key: str | None = None,
    ) -> bool:
        """Return whether `flag_key` is enabled for the given targeting key.

        `targeting_key` is typically a `user_id` or `tenant_id` for
        cohort/gradual rollout (ARCHITECTURE.md §14); `default` is
        returned if the flag provider is unreachable, so a flag-provider
        outage degrades to a fixed default rather than failing the request.
        """

    @abstractmethod
    async def invalidate(self, flag_key: str) -> None:
        """Evict any cached evaluation state for `flag_key`.

        Called by the admin write path (Milestone 3,
        `app.modules.feature_flags`) immediately after a flag or its
        assignments change, so an admin's update takes effect on the next
        evaluation rather than waiting out the cache's TTL
        (DATABASE.md §10's 30s figure is a staleness *ceiling*, not a
        floor — active invalidation is a strict improvement on it, not a
        deviation from it).
        """
