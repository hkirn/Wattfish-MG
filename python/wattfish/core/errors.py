"""Brand-neutral errors. Providers map their library exceptions onto these."""


class ProviderError(Exception):
    """Generic failure talking to the vehicle backend."""

    code = "provider_error"


class NoConnectionError(ProviderError):
    """The server cannot be reached, usually because the phone is offline."""

    code = "no_connection"


class AuthError(ProviderError):
    """Login failed or the session expired and could not be renewed."""

    code = "auth"


class VehicleUnreachableError(ProviderError):
    """The vehicle did not answer (asleep, no network)."""

    code = "unreachable"


class RequestRejectedError(ProviderError):
    """The vehicle/backend refused the command (e.g. door open, wrong state)."""

    code = "rejected"


class VehicleOnError(RequestRejectedError):
    """The vehicle is switched on (ready / key inside) and refuses remote
    commands such as locking or climate until it is switched off."""

    code = "vehicle_on"


class RateLimitedError(RequestRejectedError):
    """Too many remote commands in a row; the vehicle has to be used once
    (start with the key, switch off, lock) before it accepts them again."""

    code = "rate_limited"


class NotSupportedError(ProviderError):
    """The provider or vehicle does not offer this function."""

    code = "not_supported"


class ConfigurationError(ProviderError):
    """App is not configured (no login data, unknown provider)."""

    code = "config"
