import hashlib
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone


def check_password_reset_rate_limit(email):
    """Return True when a password-reset request for `email` is allowed.

    Counts every valid request per normalized email address and stores the
    attempts in the default cache. Attempts older than the configured
    period are ignored, so the counter expires with it.
    """
    key = "password_reset:rate:%s" % hashlib.sha256(
        email.encode("utf-8")
    ).hexdigest()
    now = timezone.now()
    window = timedelta(seconds=settings.PASSWORD_RESET_RATE_LIMIT_PERIOD)
    attempts = [ts for ts in cache.get(key, []) if ts > now - window]
    if len(attempts) >= settings.PASSWORD_RESET_RATE_LIMIT:
        cache.set(key, attempts, settings.PASSWORD_RESET_RATE_LIMIT_PERIOD)
        return False
    attempts.append(now)
    cache.set(key, attempts, settings.PASSWORD_RESET_RATE_LIMIT_PERIOD)
    return True
