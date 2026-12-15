"""Provider registry.

To add a brand: implement ``VehicleProvider`` in a new sub-package and add one
line to ``_PROVIDERS``. Provider modules are imported lazily, so a provider
whose vendor libraries are missing does not break the others.
"""

from __future__ import annotations

import importlib
import os
from typing import TYPE_CHECKING, Any

from wattfish.core.errors import ConfigurationError

if TYPE_CHECKING:
    from wattfish.core.provider import VehicleProvider

# id -> "module:Class"
_PROVIDERS: dict[str, str] = {
    "saic": "wattfish.providers.saic.provider:SaicProvider",
}
# Simulated car for UI development / tests; enable with WATTFISH_DEMO=1
_DEMO_PROVIDERS: dict[str, str] = {
    "demo": "wattfish.providers.fake.provider:FakeProvider",
}


def _available() -> dict[str, str]:
    """List the providers offered to the user.

    Returns:
        Map of provider id to "module:Class"; includes the demo vehicle only if
        the environment variable ``WATTFISH_DEMO`` is "1".
    """
    providers = dict(_PROVIDERS)
    if os.environ.get("WATTFISH_DEMO") == "1":
        providers.update(_DEMO_PROVIDERS)
    return providers


def provider_class(provider_id: str) -> type[VehicleProvider]:
    """Import the class of a provider.

    Args:
        provider_id: Registry id, e.g. "saic" or "demo".

    Returns:
        The provider class (not an instance).

    Raises:
        ConfigurationError: There is no provider with this id.
    """
    target = _available().get(provider_id) or _DEMO_PROVIDERS.get(provider_id)
    if target is None:
        raise ConfigurationError(f"unknown provider: {provider_id}")
    module_name, class_name = target.split(":")
    return getattr(importlib.import_module(module_name), class_name)


def create(provider_id: str, settings: dict[str, Any]) -> VehicleProvider:
    """Create a provider; it does not log in yet.

    Args:
        provider_id: Registry id, e.g. "saic".
        settings: Login data, keys as in the provider's ``settings_schema()``.

    Returns:
        The provider instance.

    Raises:
        ConfigurationError: There is no provider with this id.
    """
    return provider_class(provider_id)(settings)


def split_settings(
    provider_id: str, settings: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Separate the passwords from the other login data.

    Args:
        provider_id: Registry id, e.g. "saic".
        settings: Values of the login form.

    Returns:
        Two dicts: values that may be stored in a file, and non-empty values of
        the password fields.

    Raises:
        ConfigurationError: There is no provider with this id.
    """
    secret = {f.key for f in provider_class(provider_id).settings_schema() if f.kind == "password"}
    public = {k: v for k, v in settings.items() if k not in secret}
    return public, {k: v for k, v in settings.items() if k in secret and v}


def describe_all() -> list[dict[str, Any]]:
    """Provider list incl. login form schema, for the QML LoginPage.

    Returns:
        One dict per provider: ``id``, ``name`` and ``fields`` (the dicts of
        its ``SettingField`` objects).
    """
    result = []
    for provider_id in _available():
        cls = provider_class(provider_id)
        result.append(
            {
                "id": provider_id,
                "name": cls.name,
                "fields": [f.to_dict() for f in cls.settings_schema()],
            }
        )
    return result
