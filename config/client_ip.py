"""The visitor's address, for rate limits."""


def client_ip(request) -> str:
    """Apache adds the visitor's address as the last X-Forwarded-For entry."""
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return forwarded.split(",")[-1].strip() or request.META.get("REMOTE_ADDR", "")
