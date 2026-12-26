"""Scoped throttles for authentication endpoints."""
from rest_framework.throttling import SimpleRateThrottle


class ClientIPRateThrottle(SimpleRateThrottle):
    """Rate-limit by client IP regardless of authentication state.

    Login/register/refresh must not be bypassable just because the caller
    presents a valid access token, so these throttles always key on the
    remote address rather than ``request.user``.
    """

    def get_cache_key(self, request, view):
        ident = request.META.get("REMOTE_ADDR") or "unknown"
        return self.cache_format % {"scope": self.scope, "ident": ident}


class RegisterRateThrottle(ClientIPRateThrottle):
    scope = "register"


class LoginRateThrottle(ClientIPRateThrottle):
    scope = "login"


class TokenRefreshRateThrottle(ClientIPRateThrottle):
    scope = "token_refresh"


class ReservationRateThrottle(SimpleRateThrottle):
    scope = "reservation"

    def get_cache_key(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return None
        return self.cache_format % {"scope": self.scope, "ident": request.user.pk}


class TicketValidationRateThrottle(SimpleRateThrottle):
    scope = "ticket_validation"

    def get_cache_key(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return None
        return self.cache_format % {"scope": self.scope, "ident": request.user.pk}
