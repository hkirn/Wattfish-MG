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


class NotConfirmedError(ProviderError):
    """The server accepted the command, but the vehicle still reports the old
    state (e.g. charging does not start because the charger gives no power)."""

    code = "not_confirmed"


class NotSupportedError(ProviderError):
    """The provider or vehicle does not offer this function."""

    code = "not_supported"


class PasswordNeededError(ProviderError):
    """The password is not stored (or not for this login): the user enters it."""

    code = "password_needed"


class PasswordReleaseError(ProviderError):
    """The stored password has to be released by the user first, which is
    normal after a restart of the phone."""

    code = "password_release"


class PasswordLockedError(ProviderError):
    """The stored password was not released, e.g. the device lock was not
    confirmed or the secrets service is not available."""

    code = "password_locked"


class PasswordNotSavedError(ProviderError):
    """Logged in, but the password could not be stored in protected form; it is
    kept in memory until the app is closed."""

    code = "password_not_saved"


class ConfigurationError(ProviderError):
    """App is not configured (no login data, unknown provider)."""

    code = "config"
