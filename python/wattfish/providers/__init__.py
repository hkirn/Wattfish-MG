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
    providers = dict(_PROVIDERS)
    if os.environ.get("WATTFISH_DEMO") == "1":
        providers.update(_DEMO_PROVIDERS)
    return providers


def provider_class(provider_id: str) -> type[VehicleProvider]:
    target = _available().get(provider_id) or _DEMO_PROVIDERS.get(provider_id)
    if target is None:
        raise ConfigurationError(f"unknown provider: {provider_id}")
    module_name, class_name = target.split(":")
    return getattr(importlib.import_module(module_name), class_name)


def create(provider_id: str, settings: dict[str, Any]) -> VehicleProvider:
    return provider_class(provider_id)(settings)


def describe_all() -> list[dict[str, Any]]:
    """Provider list incl. login form schema, for the QML LoginPage."""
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
