"""A simple per-visitor hourly limit, shared by both app copies through the cache."""

from django.core.cache import cache

from scheduling.views_public import client_ip


class RateLimit:
    def __init__(self, name: str, per_hour: int):
        self.name, self.per_hour = name, per_hour

    def allows(self, request) -> bool:
        """Counts this request; False once the visitor has used up the hour's allowance."""
        key = f"{self.name}:{client_ip(request)}"
        count = cache.get_or_set(key, 0, timeout=3600)
        if count >= self.per_hour:
            return False
        cache.incr(key)
        return True
