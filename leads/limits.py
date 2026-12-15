"""A simple hourly limit, shared by both app copies through the cache: per visitor, or per anything else."""

from django.core.cache import cache

from scheduling.views_public import client_ip


class RateLimit:
    def __init__(self, name: str, per_hour: int):
        self.name, self.per_hour = name, per_hour

    def allows(self, request) -> bool:
        """Counts this request; False once the visitor has used up the hour's allowance."""
        return self.allows_key(client_ip(request))

    def allows_key(self, key) -> bool:
        """Counts one use for `key` (e.g. an account's id); False once its hour's allowance is used up."""
        full_key = f"{self.name}:{key}"
        count = cache.get_or_set(full_key, 0, timeout=3600)
        if count >= self.per_hour:
            return False
        cache.incr(full_key)
        return True
