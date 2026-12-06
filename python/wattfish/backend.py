"""Bridge between QML (PyOtherSide) and the brand-neutral core.

QML calls the plain functions at the bottom of this module. They return
immediately; work runs on a private asyncio loop in a background thread and
results come back as PyOtherSide events:

=================  ===========================================================
event              payload
=================  ===========================================================
``busy``           (bool running, str operation)
``loggedIn``       (list vehicles)
``loggedOut``      ()
``vehicle``        (dict: id, name, model, features[], limits{})
``status``         (dict VehicleStatus, bool fresh)
``commandDone``    (str command type)
``error``          (str code, str operation, str detail)
=================  ===========================================================

Security relevant commands (unlock, tailgate) need the optional security
code; it is verified here so that every front end follows the same rule.

Error *codes* (see core.errors) are translated to text in QML.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import TYPE_CHECKING, Any

from wattfish import __version__, apilog, providers
from wattfish.config import AppConfig, ConfigStore
from wattfish.core.commands import command_from_dict
from wattfish.core.errors import (
    AuthError,
    ConfigurationError,
    NotSupportedError,
    ProviderError,
)
from wattfish.security import PinError, PinLockedError, PinStore

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine

    from wattfish.core.models import VehicleStatus
    from wattfish.core.provider import VehicleProvider

LOG = logging.getLogger(__name__)


def _default_sender(event: str, *args: Any) -> None:
    try:
        import pyotherside  # noqa: PLC0415 - only available inside the app
    except ImportError:
        LOG.info("event %s %r", event, args)
        return
    pyotherside.send(event, *args)


class Backend:
    #: Seconds to wait after a sent command (successful or not) before reading
    #: the live status, so that the vehicle reports the new state.
    post_command_delay = 2.0

    def __init__(
        self,
        store: ConfigStore | None = None,
        sender: Callable[..., None] = _default_sender,
    ) -> None:
        self.store = store or ConfigStore()
        self.send = sender
        self.config: AppConfig = self.store.load()
        self.provider: VehicleProvider | None = None
        self.pins = PinStore(self.store.directory / "security.json")
        apilog.configure(self.store.load_preferences()["api_log"])
        # Last known status of the selected vehicle. Responses that only carry
        # part of the values (e.g. the server's cached status) are merged into
        # it, so values like the odometer do not disappear again.
        self._status: VehicleStatus | None = None
        # Vehicle description last sent to QML ("vehicle" event)
        self._meta: dict[str, Any] | None = None
        self.loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self.loop.run_forever, name="wattfish-loop", daemon=True)
        self._thread.start()

    # ---- infrastructure ---------------------------------------------------
    def _submit(self, operation: str, coro: Coroutine[Any, Any, Any]) -> Any:
        """Run ``coro`` on the loop; report busy state and errors to QML."""

        async def wrapper() -> Any:
            self.send("busy", True, operation)
            try:
                return await coro
            except PinLockedError as exc:
                self.send("error", exc.code, operation, str(exc.seconds))
            except ProviderError as exc:
                self.send("error", exc.code, operation, str(exc))
            except Exception as exc:  # noqa: BLE001 - never kill the loop
                LOG.exception("%s failed", operation)
                self.send("error", "internal", operation, f"{type(exc).__name__}: {exc}")
            finally:
                self.send("busy", False, operation)
            return None

        return asyncio.run_coroutine_threadsafe(wrapper(), self.loop)

    def _require_provider(self) -> VehicleProvider:
        if self.provider is None:
            if not self.config.is_complete:
                raise ConfigurationError("not configured")
            self.provider = providers.create(self.config.provider, self.config.settings)
        return self.provider

    def _vehicle_meta(self) -> dict[str, Any]:
        provider = self._require_provider()
        vid = self.config.vehicle_id
        return {
            "id": vid,
            "features": sorted(f.value for f in provider.capabilities(vid)),
            "limits": provider.climate_limits(vid).to_dict(),
        }

    # ---- API for QML ----------------------------------------------------------
    def startup(self) -> dict[str, Any]:
        """Synchronous: what the UI needs to pick its first page."""
        return {
            "configured": self.config.is_complete and bool(self.config.vehicle_id),
            "provider": self.config.provider,
            "providers": providers.describe_all(),
            "version": __version__,
            "pin_set": self.pins.is_set(),
        }

    def login(self, provider_id: str, settings: dict[str, Any]) -> None:
        async def run() -> None:
            await self._close_provider()
            provider = providers.create(provider_id, settings)
            try:
                await provider.login()
                vehicles = await provider.list_vehicles()
            except BaseException:
                await provider.close()
                raise
            self.provider = provider
            self._status = None
            self._meta = None
            self.config = AppConfig(provider=provider_id, settings=dict(settings))
            if len(vehicles) == 1:
                self.config.vehicle_id = vehicles[0].id
            self.store.save(self.config)
            self.send("loggedIn", [v.to_dict() for v in vehicles])
            if self.config.vehicle_id:
                await self._announce_vehicle()

        self._submit("login", run())

    def select_vehicle(self, vehicle_id: str) -> None:
        async def run() -> None:
            if vehicle_id != self.config.vehicle_id:
                self._status = None
            self.config.vehicle_id = vehicle_id
            self.store.save(self.config)
            await self._announce_vehicle()

        self._submit("selectVehicle", run())

    def resume(self) -> None:
        """App start with existing config: announce vehicle + cached status."""
        self._submit("resume", self._announce_vehicle())

    async def _announce_vehicle(self) -> None:
        provider = self._require_provider()
        vehicles = await provider.list_vehicles()  # also fills provider caches
        meta = self._vehicle_meta()
        info = next((v for v in vehicles if v.id == self.config.vehicle_id), None)
        if info:
            meta.update(name=info.name, model=info.model, brand=info.brand)
        self._meta = meta
        self.send("vehicle", meta)
        await self._refresh(fresh=False)

    async def _refresh(self, *, fresh: bool) -> None:
        provider = self._require_provider()
        status = await provider.get_status(self.config.vehicle_id, fresh=fresh)
        self._apply_status(status, fresh=fresh)

    def _apply_status(self, status: VehicleStatus, *, fresh: bool) -> None:
        """Merge ``status`` into the last known one and send it to QML."""
        if self._status is not None:
            status = self._status.merged_with(status)
        self._status = status
        self.send("status", status.to_dict(), fresh)
        self._update_vehicle_meta()

    def _update_vehicle_meta(self) -> None:
        """Re-send the vehicle description if a status changed what it offers.

        Providers may learn capabilities from the status (e.g. seat heating
        reported by the car), so the UI gets the new feature list.
        """
        if self._meta is None or self._meta.get("id") != self.config.vehicle_id:
            return
        current = self._vehicle_meta()
        if current["features"] != self._meta["features"] or current["limits"] != self._meta["limits"]:
            self._meta = {**self._meta, **current}
            self.send("vehicle", self._meta)

    async def _refresh_after_command(self) -> None:
        """Read the live status so the UI shows the effect of the command.

        Runs after every sent command, also after a failed one (the vehicle
        may have executed it anyway). The command's own result was already
        reported, so a failing live read only falls back to the server's
        cached status instead of reporting another error.
        """
        self.send("busy", True, "refresh")
        try:
            if self.post_command_delay:
                await asyncio.sleep(self.post_command_delay)
            try:
                await self._refresh(fresh=True)
            except AuthError:
                raise
            except ProviderError as exc:
                LOG.warning("live status after command failed: %s", exc)
                await self._refresh(fresh=False)
        finally:
            self.send("busy", False, "refresh")

    def refresh(self, fresh: bool = True) -> None:
        self._submit("refresh", self._refresh(fresh=bool(fresh)))

    def run_command(self, command: dict[str, Any], pin: str | None = None) -> None:
        cmd = command_from_dict(command)

        async def run() -> None:
            # Errors before cmd.run() mean the command was never sent: they go
            # to _submit() as usual and no status is read.
            if cmd.security_relevant:
                self.pins.verify(pin)
            provider = self._require_provider()
            try:
                reply_status = await cmd.run(provider, self.config.vehicle_id)
            except (AuthError, NotSupportedError):
                raise  # not sent (login failed / function not offered)
            except ProviderError as exc:
                # The request reached the backend but no success came back
                # (unreachable, rejected, timeout, server error 500 ...). The
                # vehicle may still have executed it: read the status first and
                # only report the error if the status does not show the
                # requested state.
                status_after = None  # only a status read after the command counts
                try:
                    await self._refresh_after_command()
                    status_after = self._status
                except ProviderError:
                    LOG.warning("no status after failed %s", cmd.type, exc_info=True)
                if cmd.confirmed_by(status_after):
                    LOG.warning("%s reported %s but the status confirms it", cmd.type, exc.code)
                    self.send("commandDone", cmd.type)
                else:
                    self.send("error", exc.code, cmd.type, str(exc))
                return
            if reply_status is not None and cmd.confirmed_by(reply_status):
                # the reply already carries the new state: no further request
                # (saves ~10-15 s and keeps the car awake shorter)
                self.send("commandDone", cmd.type)
                self._apply_status(reply_status, fresh=True)
                return
            self.send("commandDone", cmd.type)
            await self._refresh_after_command()  # reply unclear: read the status

        self._submit(cmd.type, run())

    # ---- security code (synchronous, return a result dict) -------------------
    def security_status(self) -> dict[str, Any]:
        return self.pins.status()

    def _pin_result(self, func: Any) -> dict[str, Any]:
        try:
            func()
        except PinLockedError as exc:
            return {"ok": False, "code": exc.code, "seconds": exc.seconds, **self.pins.status()}
        except PinError as exc:
            return {"ok": False, "code": exc.code, "seconds": 0, **self.pins.status()}
        return {"ok": True, "code": "", "seconds": 0, **self.pins.status()}

    def set_pin(self, new: str, old: str | None = None) -> dict[str, Any]:
        return self._pin_result(lambda: self.pins.set_pin(new, old or None))

    def clear_pin(self, old: str) -> dict[str, Any]:
        return self._pin_result(lambda: self.pins.clear(old))

    # ---- API log (synchronous) -------------------------------------------------
    def api_log_status(self) -> dict[str, Any]:
        return apilog.status()

    def set_api_log(self, enabled: bool) -> dict[str, Any]:
        self.store.save_preferences(api_log=bool(enabled))
        apilog.configure(bool(enabled))
        return apilog.status()

    def clear_api_log(self) -> dict[str, Any]:
        apilog.clear()
        return apilog.status()

    def logout(self) -> None:
        async def run() -> None:
            if self.provider is not None:
                await self.provider.logout()
            await self._close_provider()
            self.store.clear()
            self.config = AppConfig()
            self._status = None
            self._meta = None
            self.send("loggedOut")

        self._submit("logout", run())

    async def _close_provider(self) -> None:
        if self.provider is not None:
            try:
                await self.provider.close()
            finally:
                self.provider = None

    def shutdown(self) -> None:
        fut = asyncio.run_coroutine_threadsafe(self._close_provider(), self.loop)
        try:
            fut.result(timeout=3)
        except Exception:  # noqa: BLE001
            LOG.debug("close failed", exc_info=True)
        self.loop.call_soon_threadsafe(self.loop.stop)


# ---- module level functions for PyOtherSide --------------------------------
_backend: Backend | None = None


def _get() -> Backend:
    global _backend  # noqa: PLW0603
    if _backend is None:
        _backend = Backend()
    return _backend


def startup() -> dict[str, Any]:
    return _get().startup()


def login(provider_id: str, settings: dict[str, Any]) -> None:
    _get().login(provider_id, dict(settings))


def resume() -> None:
    _get().resume()


def select_vehicle(vehicle_id: str) -> None:
    _get().select_vehicle(vehicle_id)


def refresh(fresh: bool = True) -> None:
    _get().refresh(fresh)


def run_command(command: dict[str, Any], pin: str | None = None) -> None:
    _get().run_command(dict(command), pin or None)


def licenses() -> list[dict[str, Any]]:
    from wattfish import licenses as lic  # noqa: PLC0415

    return lic.all_licenses()


def security_status() -> dict[str, Any]:
    return _get().security_status()


def set_pin(new: str, old: str | None = None) -> dict[str, Any]:
    return _get().set_pin(new, old)


def api_log_status() -> dict[str, Any]:
    return _get().api_log_status()


def set_api_log(enabled: bool) -> dict[str, Any]:
    return _get().set_api_log(enabled)


def clear_api_log() -> dict[str, Any]:
    return _get().clear_api_log()


def clear_pin(old: str) -> dict[str, Any]:
    return _get().clear_pin(old)


def logout() -> None:
    _get().logout()


def shutdown() -> None:
    if _backend is not None:
        _backend.shutdown()
