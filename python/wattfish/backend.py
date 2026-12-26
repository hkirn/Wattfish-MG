"""Bridge between QML (PyOtherSide) and the brand-neutral core.

QML calls the plain functions at the bottom of this module. They return
immediately; work runs on a private asyncio loop in a background thread and
results come back as PyOtherSide events:

=================  ===========================================================
event              payload
=================  ===========================================================
``busy``           (bool running, str operation)
``loggedIn``       (list vehicles)
``loggedOut``      (bool password removed from the protected storage)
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
import json
import logging
import threading
import time
import uuid
from typing import TYPE_CHECKING, Any

from wattfish import __version__, apilog, providers
from wattfish.config import AppConfig, ConfigStore
from wattfish.core.commands import command_from_dict
from wattfish.core.errors import (
    AuthError,
    ConfigurationError,
    NotConfirmedError,
    NotSupportedError,
    PasswordLockedError,
    PasswordNeededError,
    PasswordNotSavedError,
    PasswordReleaseError,
    ProviderError,
)
from wattfish.core.models import VehicleStatus
from wattfish.secretstore import SecretsError, SecretsLockedError, SecretStore
from wattfish.security import PinError, PinLockedError, PinStore

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine

    from wattfish.core.commands import Command
    from wattfish.core.provider import VehicleProvider

LOG = logging.getLogger(__name__)


def _default_sender(event: str, *args: Any) -> None:
    """Send an event to QML via PyOtherSide; outside the app only log it.

    Args:
        event: Event name, see the table at the top of this module.
        args: Payload of the event (JSON-like values).
    """
    try:
        import pyotherside  # noqa: PLC0415 - only available inside the app
    except ImportError:
        LOG.info("event %s %r", event, args)
        return
    pyotherside.send(event, *args)


class Backend:
    """State and operations behind the UI; one instance per app."""

    #: Seconds to wait after a sent command (successful or not) before reading
    #: the live status, so that the vehicle reports the new state. Commands can
    #: ask for more (``Command.settle_seconds``); 0 = never wait (tests).
    post_command_delay = 2.0
    #: Minimum seconds between the last status and an automatic sync().
    sync_min_interval = 60.0
    #: Values only a live status contains are kept while the cached status is
    #: at most this many seconds newer than the last live one.
    live_values_max_age = 600

    def __init__(
        self,
        store: ConfigStore | None = None,
        sender: Callable[..., None] = _default_sender,
        secrets: SecretStore | None = None,
    ) -> None:
        """Load the configuration and start the background loop.

        Args:
            store: Configuration storage; None = the app's config directory.
            sender: Called as ``sender(event, *payload)``, usually from the
                background thread. Tests pass their own.
            secrets: Protected storage of the password; None = Sailfish Secrets.
        """
        self.store = store or ConfigStore()
        self.send = sender
        self.secrets = secrets or SecretStore()
        # password fields of the login form once known, only kept in memory
        self._passwords: dict[str, Any] | None = None
        self._outdated = self.store.remove_outdated()
        if not self.store.load().is_complete:
            self.store.clear_cli_password()  # belongs to no login any more
        self.config: AppConfig = self.store.load()
        self.provider: VehicleProvider | None = None
        self.pins = PinStore(self.store.directory / "security.json")
        apilog.configure(self.store.load_preferences()["api_log"])
        # Last known status of the selected vehicle. Responses that only carry
        # part of the values (e.g. the server's cached status) are merged into
        # it, so values like the odometer do not disappear again.
        self._status: VehicleStatus | None = None
        self._live_timestamp: int | None = None  # data time of the last live status
        self._last_read = 0.0                    # wall clock of the last status read
        self._active = 0                         # running operations (loop thread only)
        self._syncing = False
        # Operations run one after the other in the order they were started, so
        # that commands do not overlap and an older reply never overwrites the
        # status of a newer one. Both are only used on the loop thread.
        self._operation_lock = asyncio.Lock()
        self._tasks: set[asyncio.Task[Any]] = set()  # running or waiting
        # Vehicle description last sent to QML ("vehicle" event)
        self._meta: dict[str, Any] | None = None
        self.loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self.loop.run_forever, name="wattfish-loop", daemon=True)
        self._thread.start()

    # ---- infrastructure ---------------------------------------------------
    def _submit(
        self, operation: str, coro: Coroutine[Any, Any, Any], *, cancel_others: bool = False
    ) -> Any:
        """Run ``coro`` on the loop; report busy state and errors to QML.

        Waits until the operations started before are finished.

        Args:
            operation: Name for the busy state and error events, e.g. "refresh".
            coro: Coroutine to run.
            cancel_others: True = abort the operations started before instead of
                waiting for them. A command already sent is not taken back.

        Returns:
            ``concurrent.futures.Future``; its result is None if ``coro`` failed.
        """

        async def wrapper() -> Any:
            """Await ``coro`` and turn its exceptions into ``error`` events."""
            task = asyncio.current_task()
            if cancel_others:
                for other in self._tasks:
                    other.cancel()
            self._tasks.add(task)
            self._active += 1
            self.send("busy", True, operation)
            try:
                async with self._operation_lock:
                    return await coro
            except PinLockedError as exc:
                self.send("error", exc.code, operation, str(exc.seconds))
            except ProviderError as exc:
                self.send("error", exc.code, operation, str(exc))
            except Exception as exc:  # noqa: BLE001 - never kill the loop
                LOG.exception("%s failed", operation)
                self.send("error", "internal", operation, f"{type(exc).__name__}: {exc}")
            finally:
                coro.close()  # no effect unless cancelled while still waiting
                self._tasks.discard(task)
                self._active -= 1
                self.send("busy", False, operation)
            return None

        return asyncio.run_coroutine_threadsafe(wrapper(), self.loop)

    async def _blocking(self, func: Callable[[], Any]) -> Any:
        """Run a blocking function in a thread of its own and wait for it.

        Not ``asyncio.to_thread``: its threads would keep the app from exiting
        while the system waits for the device lock.

        Args:
            func: Function without parameters.

        Returns:
            Its result; its exception is raised here.
        """
        future = self.loop.create_future()

        def finish(result: Any, error: BaseException | None) -> None:
            """Hand over the outcome (loop thread); nobody may wait any more.

            Args:
                result: Return value of ``func``.
                error: Exception of ``func`` or None.
            """
            if future.done():
                return
            if error is None:
                future.set_result(result)
            else:
                future.set_exception(error)

        def run() -> None:
            """Call ``func`` in the new thread."""
            result, error = None, None
            try:
                result = func()
            except Exception as exc:  # noqa: BLE001 - raised by the waiting coroutine
                error = exc
            try:
                self.loop.call_soon_threadsafe(finish, result, error)
            except RuntimeError:
                LOG.debug("loop closed before the thread finished")

        threading.Thread(target=run, name="wattfish-secrets", daemon=True).start()
        return await future

    async def _load_passwords(self, *, ask: bool = False) -> dict[str, Any]:
        """Return the password fields of the login, from memory or the storage.

        Args:
            ask: True = the system may ask the user for the device lock.

        Raises:
            PasswordNeededError: Nothing (matching) is stored.
            PasswordReleaseError: ``ask`` is False, but the question is necessary.
            PasswordLockedError: The storage did not release the password.
        """
        if self._passwords is None:
            if not self.config.has_password:
                return {}
            if not self.config.password_id:
                raise PasswordNeededError("password not stored")
            try:
                raw = await self._blocking(lambda: self.secrets.read(ask))
            except SecretsLockedError as exc:
                raise PasswordReleaseError(str(exc)) from exc
            except SecretsError as exc:
                LOG.warning("password not released: %s", exc)
                raise PasswordLockedError(str(exc)) from exc
            try:
                entry = json.loads(raw or "{}")
                matches = entry.get("id") == self.config.password_id
                values = entry.get("values")
            except (ValueError, AttributeError):  # message would contain the text
                matches = False
            if not matches or not isinstance(values, dict):
                raise PasswordNeededError("no matching password stored")
            self._passwords = values
        return self._passwords

    async def _save_passwords(self, passwords: dict[str, Any]) -> str:
        """Store the password fields in the protected storage.

        Args:
            passwords: Values by field key.

        Returns:
            Id of the entry for ``AppConfig.password_id``.

        Raises:
            SecretsError: Not stored.
        """
        entry_id = uuid.uuid4().hex
        raw = json.dumps({"id": entry_id, "values": passwords})
        await self._blocking(lambda: self.secrets.write(raw))
        return entry_id

    async def _require_provider(self) -> VehicleProvider:
        """Return the provider, creating it from the configuration if needed.

        Raises:
            ConfigurationError: The app is not logged in.
            PasswordNeededError: The password is not stored.
            PasswordReleaseError: The user has to release the password first.
            PasswordLockedError: The storage did not release the password.
        """
        if self.provider is None:
            if not self.config.is_complete:
                raise ConfigurationError("not configured")
            passwords = await self._load_passwords()
            self.provider = providers.create(
                self.config.provider, {**self.config.settings, **passwords})
        return self.provider

    def _vehicle_meta(self, provider: VehicleProvider) -> dict[str, Any]:
        """Describe the selected vehicle as far as the provider knows it.

        Args:
            provider: Provider of the vehicle.

        Returns:
            Dict with ``id``, ``features`` (sorted names) and ``limits``.
        """
        vid = self.config.vehicle_id
        return {
            "id": vid,
            "features": sorted(f.value for f in provider.capabilities(vid)),
            "limits": provider.climate_limits(vid).to_dict(),
        }

    # ---- API for QML ----------------------------------------------------------
    def startup(self) -> dict[str, Any]:
        """Synchronous: what the UI needs to pick its first page.

        Returns:
            Dict with ``configured`` (logged in and vehicle selected), ``provider``
            (id), ``settings`` (login data without password, to fill in the
            form), ``providers`` (list with form fields), ``version``,
            ``pin_set``, ``show_map`` (map on the position page allowed),
            ``cli_allowed`` (password stored for the command line) and
            ``outdated`` (login data of an older version was just deleted).
        """
        return {
            "configured": self.config.is_complete and bool(self.config.vehicle_id),
            "provider": self.config.provider,
            "settings": dict(self.config.settings),
            "outdated": self._outdated,
            "providers": providers.describe_all(),
            "version": __version__,
            "pin_set": self.pins.is_set(),
            "show_map": self.store.load_preferences()["show_map"],
            "cli_allowed": self.store.cli_allowed(),
        }

    def login(self, provider_id: str, settings: dict[str, Any]) -> None:
        """Log in and store the login data; result via ``loggedIn`` or ``error``.

        A single vehicle of the account is selected automatically. The password
        goes to the protected storage; if that fails, the login is valid until
        the app is closed and ``password_not_saved`` is reported. If the user
        allowed the command line, its copy of the password is replaced as well.

        Args:
            provider_id: Registry id of the provider, e.g. "saic".
            settings: Values of the login form, keys as in its ``fields``.
        """
        async def run() -> None:
            """Do the login on the background loop."""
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
            self._live_timestamp = None
            self._meta = None
            public, passwords = providers.split_settings(provider_id, settings)
            self._passwords = passwords
            self._outdated = False
            self.config = AppConfig(provider=provider_id, settings=public,
                                    has_password=bool(passwords))
            if len(vehicles) == 1:
                self.config.vehicle_id = vehicles[0].id
            cli_allowed = self.store.cli_allowed()
            self.store.clear_cli_password()  # never combined with another account
            # before the system possibly asks for the device lock: an older
            # entry is no longer used if the app is closed meanwhile
            self.store.save(self.config)
            if cli_allowed:
                self.store.save_cli_password(passwords)
            not_saved = None
            if passwords:
                try:
                    self.config.password_id = await self._save_passwords(passwords)
                    self.store.save(self.config)
                except SecretsError as exc:
                    LOG.warning("password not stored: %s", exc)
                    not_saved = PasswordNotSavedError(str(exc))
            self.pins.reset_if_damaged()  # the user proved to own the account
            self.send("loggedIn", [v.to_dict() for v in vehicles])
            if not_saved:
                self.send("error", not_saved.code, "savePassword", str(not_saved))
            if self.config.vehicle_id:
                await self._announce_vehicle()

        self._submit("login", run())

    def select_vehicle(self, vehicle_id: str) -> None:
        """Select a vehicle of the account and read its cached status.

        Args:
            vehicle_id: Id from the ``loggedIn`` event.
        """
        async def run() -> None:
            """Store the selection and announce the vehicle."""
            if vehicle_id != self.config.vehicle_id:
                self._status = None
                self._live_timestamp = None
                self._meta = None
            self.config.vehicle_id = vehicle_id
            self.store.save(self.config)
            await self._announce_vehicle()

        self._submit("selectVehicle", run())

    def resume(self) -> None:
        """App start with existing config: announce vehicle + cached status."""
        self._submit("resume", self._announce_vehicle())

    def release_password(self) -> None:
        """Let the system ask for the device lock, then continue like at app start.

        The only place that triggers this question when reading: the UI explains
        it first (error ``password_release``).
        """
        async def run() -> None:
            """Read the password and announce the vehicle."""
            await self._load_passwords(ask=True)
            await self._announce_vehicle()

        self._submit("releasePassword", run())

    def sync(self) -> None:
        """App came back to the foreground: take over newer cached data.

        Reads only the server's cached status (does not wake the vehicle) and
        runs silently: no busy state and no error, the user did not ask for it.
        """
        asyncio.run_coroutine_threadsafe(self._sync(), self.loop)

    async def _sync(self) -> None:
        """Do the work of :meth:`sync`, unless it is not needed or not possible."""
        if not self.config.is_complete or not self.config.vehicle_id:
            return
        # wall clock: the monotonic clock stops while the phone sleeps
        recently = 0 <= time.time() - self._last_read < self.sync_min_interval
        if self._syncing or self._active or recently:
            return
        if self.provider is None and self._passwords is None and self.config.has_password:
            return  # not released yet, the user has to start that
        self._syncing = True
        task = asyncio.current_task()
        self._tasks.add(task)
        try:
            if self._meta is None:  # app start failed, e.g. without network
                async with self._operation_lock:
                    await self._announce_vehicle()
                return
            provider = await self._require_provider()
            vehicle_id = self.config.vehicle_id
            status = await provider.get_status(vehicle_id, fresh=False)
            if provider is self.provider and vehicle_id == self.config.vehicle_id:
                self._apply_cached_if_newer(status)
        except ProviderError as exc:
            LOG.info("sync failed: %s", exc)
        except Exception:  # noqa: BLE001 - never bother the user with it
            LOG.warning("sync failed", exc_info=True)
        finally:
            self._tasks.discard(task)
            self._syncing = False

    def _apply_cached_if_newer(self, status: VehicleStatus) -> None:
        """Take over a cached status unless the known one is as recent.

        The server's cache may lag behind, e.g. right after a command. Values
        it does not contain (charging, interior temperature, seat heating ...)
        are dropped once they are outdated, they would look current next to
        the new time. The odometer stays: it is still the last known value.
        So does the position, which the cache may lack as well but which carries
        its own time.

        Args:
            status: Status from the server's cache; ignored without a timestamp
                if the time of the known status is known.
        """
        self._last_read = time.time()
        known = self._status
        if known is not None and known.timestamp is not None:
            if status.timestamp is None or status.timestamp <= known.timestamp:
                return
            live = self._live_timestamp
            if live is None or status.timestamp - live > self.live_values_max_age:
                self._status = VehicleStatus(
                    odometer_km=known.odometer_km, **known.position_values()
                )
        self._apply_status(status, fresh=False)

    async def _announce_vehicle(self) -> None:
        """Send the vehicle description and the cached status to QML."""
        await self._send_vehicle()
        await self._refresh(fresh=False)

    async def _send_vehicle(self) -> None:
        """Read the vehicle list and send the description of the selected one."""
        provider = await self._require_provider()
        vehicles = await provider.list_vehicles()  # also fills provider caches
        meta = self._vehicle_meta(provider)
        info = next((v for v in vehicles if v.id == self.config.vehicle_id), None)
        if info:
            meta.update(name=info.name, model=info.model, brand=info.brand)
        self._meta = meta
        self.send("vehicle", meta)

    async def _refresh(self, *, fresh: bool) -> VehicleStatus:
        """Read the status and send it to QML.

        Also sends the vehicle description if that failed before, e.g. because
        the app was started without network: without it QML shows no buttons.

        Args:
            fresh: True = wake the car for live data, False = server's cache.

        Returns:
            The status as read, without the values known before.
        """
        provider = await self._require_provider()
        if self._meta is None:
            await self._send_vehicle()
        status = await provider.get_status(self.config.vehicle_id, fresh=fresh)
        self._apply_status(status, fresh=fresh)
        return status

    def _apply_status(self, status: VehicleStatus, *, fresh: bool) -> None:
        """Merge ``status`` into the last known one and send it to QML.

        Args:
            status: New, possibly partial status.
            fresh: Whether it comes directly from the car (live read or reply).
        """
        if self._status is not None:
            status = self._status.merged_with(status)
        self._status = status
        self._last_read = time.time()
        if fresh:
            self._live_timestamp = status.timestamp
        self.send("status", status.to_dict(), fresh)
        self._update_vehicle_meta()

    def _update_vehicle_meta(self) -> None:
        """Re-send the vehicle description if a status changed what it offers.

        Providers may learn capabilities from the status (e.g. seat heating
        reported by the car), so the UI gets the new feature list.
        """
        if self.provider is None or self._meta is None:
            return
        if self._meta.get("id") != self.config.vehicle_id:
            return
        current = self._vehicle_meta(self.provider)
        if current["features"] != self._meta["features"] or current["limits"] != self._meta["limits"]:
            self._meta = {**self._meta, **current}
            self.send("vehicle", self._meta)

    async def _refresh_after_command(self, settle_seconds: float = 0.0) -> VehicleStatus | None:
        """Read the live status so the UI shows the effect of the command.

        Runs after every sent command, also after a failed one (the vehicle
        may have executed it anyway). The command's own result was already
        reported, so a failing live read only falls back to the server's
        cached status (if it is newer) instead of reporting another error.

        Args:
            settle_seconds: Time the vehicle needs to report the new state;
                ``post_command_delay`` is the minimum.

        Returns:
            The live status as read from the car. None if only the cached one
            was available: it may be older than the command and proves nothing.
        """
        self.send("busy", True, "refresh")
        try:
            if self.post_command_delay:
                await asyncio.sleep(max(self.post_command_delay, settle_seconds))
            try:
                return await self._refresh(fresh=True)
            except AuthError:
                raise
            except ProviderError as exc:
                LOG.warning("live status after command failed: %s", exc)
                provider = await self._require_provider()
                status = await provider.get_status(self.config.vehicle_id, fresh=False)
                self._apply_cached_if_newer(status)
                return None
        finally:
            self.send("busy", False, "refresh")

    async def _confirm(self, cmd: Command) -> None:
        """Report the result of an accepted command after checking the vehicle.

        The status is read up to twice because e.g. charging needs a while to
        start. A status that cannot tell counts as success: the server accepted
        the command.

        Args:
            cmd: Command that was sent successfully.

        Raises:
            NotConfirmedError: The vehicle still reports the old state.
        """
        for _ in range(2):
            status = await self._refresh_after_command(cmd.settle_seconds)
            if cmd.confirmed_by(status) is not False:
                self.send("commandDone", cmd.type)
                return
        raise NotConfirmedError(cmd.type)

    def refresh(self, fresh: bool = True) -> None:
        """Read the status; result via ``status`` or ``error``.

        Args:
            fresh: True = wake the car for live data, False = server's cache.
        """
        self._submit("refresh", self._refresh(fresh=bool(fresh)))

    def run_command(self, command: dict[str, Any], pin: str | None = None) -> None:
        """Execute a command; result via ``commandDone`` or ``error``.

        Args:
            command: Serialised command, e.g. ``{"type": "lock"}``, see
                ``core.commands``.
            pin: Security code entered by the user; only checked for commands that
                open the vehicle and if a code is set.

        Raises:
            ValueError: ``command`` is invalid.
        """
        cmd = command_from_dict(command)

        async def run() -> None:
            """Check the code, send the command and bring the status up to date."""
            # Errors before cmd.run() mean the command was never sent: they go
            # to _submit() as usual and no status is read.
            if cmd.security_relevant:
                self.pins.verify(pin)
            provider = await self._require_provider()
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
                status_after = None  # only live data read after the command counts
                try:
                    status_after = await self._refresh_after_command(cmd.settle_seconds)
                except ProviderError:
                    LOG.warning("no status after failed %s", cmd.type, exc_info=True)
                if cmd.confirmed_by(status_after):
                    LOG.warning("%s reported %s but the status confirms it", cmd.type, exc.code)
                    self.send("commandDone", cmd.type)
                else:
                    self.send("error", exc.code, cmd.type, str(exc))
                return
            if cmd.needs_confirmation:
                await self._confirm(cmd)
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
        """Return ``pin_set`` and ``locked_seconds`` of the security code."""
        return self.pins.status()

    def _pin_result(self, func: Any) -> dict[str, Any]:
        """Run a change of the security code and describe the outcome for QML.

        Args:
            func: Function without parameters that raises ``PinError`` on failure.

        Returns:
            Dict with ``ok``, ``code`` (error code or ""), ``seconds`` (remaining
            lock time), ``pin_set`` and ``locked_seconds``.
        """
        try:
            func()
        except PinLockedError as exc:
            return {"ok": False, "code": exc.code, "seconds": exc.seconds, **self.pins.status()}
        except PinError as exc:
            return {"ok": False, "code": exc.code, "seconds": 0, **self.pins.status()}
        return {"ok": True, "code": "", "seconds": 0, **self.pins.status()}

    def set_pin(self, new: str, old: str | None = None) -> dict[str, Any]:
        """Set or change the security code.

        Args:
            new: New code, 4-8 digits.
            old: Current code, required if one is set.

        Returns:
            Outcome, see :meth:`_pin_result`.
        """
        return self._pin_result(lambda: self.pins.set_pin(new, old or None))

    def clear_pin(self, old: str) -> dict[str, Any]:
        """Remove the security code.

        Args:
            old: Current code.

        Returns:
            Outcome, see :meth:`_pin_result`.
        """
        return self._pin_result(lambda: self.pins.clear(old))

    # ---- preferences (synchronous) ---------------------------------------------
    def set_show_map(self, enabled: bool) -> bool:
        """Allow or forbid the map on the position page and remember the choice.

        Args:
            enabled: False = never contact the map server.

        Returns:
            The stored choice.
        """
        return self.store.save_preferences(show_map=bool(enabled))["show_map"]

    # ---- command line (synchronous) --------------------------------------------
    def set_cli_allowed(self, allowed: bool) -> dict[str, Any]:
        """Allow or forbid ``wattfish-cli`` to log in.

        It cannot read the protected storage, so allowing it stores the password
        in a weakly encrypted file; the UI warns before. Forbidding deletes that file.

        Args:
            allowed: The user's choice.

        Returns:
            Dict with ``allowed`` (state now) and ``code``: "" = done,
            "password_release" = the password is not known yet, "cli_failed" =
            the file could not be changed.
        """
        code = ""
        try:
            if not allowed:
                self.store.clear_cli_password()
            elif self._passwords is None and self.config.has_password:
                code = "password_release"
            else:
                self.store.save_cli_password(self._passwords or {})
        except OSError as exc:
            LOG.warning("command line access not changed: %s", exc)
            code = "cli_failed"
        return {"allowed": self.store.cli_allowed(), "code": code}

    # ---- API log (synchronous) -------------------------------------------------
    def api_log_status(self) -> dict[str, Any]:
        """Return ``enabled``, ``path`` and ``size`` (bytes) of the API log."""
        return apilog.status()

    def set_api_log(self, enabled: bool) -> dict[str, Any]:
        """Switch the API log on or off and remember the choice.

        Args:
            enabled: True = write the log.

        Returns:
            New state, see :meth:`api_log_status`.
        """
        self.store.save_preferences(api_log=bool(enabled))
        apilog.configure(bool(enabled))
        return apilog.status()

    def clear_api_log(self) -> dict[str, Any]:
        """Delete the log files; returns the new state like :meth:`api_log_status`."""
        apilog.clear()
        return apilog.status()

    def logout(self) -> None:
        """End the session and delete the login data; result via ``loggedOut``.

        Running operations are aborted, so nothing arrives after the logout.
        The security code and the preferences are kept. ``loggedOut`` carries
        False if the password is still in the protected storage; nothing refers
        to it any more and the next login replaces it.
        """
        async def run() -> None:
            """Do the logout on the background loop."""
            if self.provider is not None:
                await self.provider.logout()
            await self._close_provider()
            self.store.clear()
            stored = bool(self.config.password_id)
            self.config = AppConfig()
            self._passwords = None
            self._status = None
            self._live_timestamp = None
            self._meta = None
            removed = True
            if stored:
                try:
                    await self._blocking(self.secrets.delete)
                except SecretsError as exc:
                    LOG.warning("password not deleted: %s", exc)
                    removed = False
            self.send("loggedOut", removed)

        self._submit("logout", run(), cancel_others=True)

    async def _close_provider(self) -> None:
        """Close and forget the provider, if there is one."""
        if self.provider is not None:
            try:
                await self.provider.close()
            finally:
                self.provider = None

    def shutdown(self) -> None:
        """Close connections (waits up to 3 s) and stop the loop when the app exits."""
        fut = asyncio.run_coroutine_threadsafe(self._close_provider(), self.loop)
        try:
            fut.result(timeout=3)
        except Exception:  # noqa: BLE001
            LOG.debug("close failed", exc_info=True)
        self.loop.call_soon_threadsafe(self.loop.stop)


# ---- module level functions for PyOtherSide --------------------------------
_backend: Backend | None = None


def _get() -> Backend:
    """Return the backend of the app, created on first use."""
    global _backend  # noqa: PLW0603
    if _backend is None:
        _backend = Backend()
    return _backend


def startup() -> dict[str, Any]:
    """Return what the UI needs at start; see :meth:`Backend.startup`."""
    return _get().startup()


def login(provider_id: str, settings: dict[str, Any]) -> None:
    """Log in; see :meth:`Backend.login`.

    Args:
        provider_id: Registry id of the provider, e.g. "saic".
        settings: Values of the login form.
    """
    _get().login(provider_id, dict(settings))


def resume() -> None:
    """Show the configured vehicle at app start; see :meth:`Backend.resume`."""
    _get().resume()


def release_password() -> None:
    """Ask for the stored password; see :meth:`Backend.release_password`."""
    _get().release_password()


def sync() -> None:
    """Take over newer cached data; see :meth:`Backend.sync`."""
    _get().sync()


def select_vehicle(vehicle_id: str) -> None:
    """Select a vehicle; see :meth:`Backend.select_vehicle`.

    Args:
        vehicle_id: Id from the ``loggedIn`` event.
    """
    _get().select_vehicle(vehicle_id)


def refresh(fresh: bool = True) -> None:
    """Read the status; see :meth:`Backend.refresh`.

    Args:
        fresh: True = wake the car for live data, False = server's cache.
    """
    _get().refresh(fresh)


def run_command(command: dict[str, Any], pin: str | None = None) -> None:
    """Execute a command; see :meth:`Backend.run_command`.

    Args:
        command: Serialised command, e.g. ``{"type": "lock"}``.
        pin: Security code; QML passes "" if none was entered.
    """
    _get().run_command(dict(command), pin or None)


def licenses() -> list[dict[str, Any]]:
    """Return the licenses of the app and its libraries, see ``wattfish.licenses``."""
    from wattfish import licenses as lic  # noqa: PLC0415

    return lic.all_licenses()


def security_status() -> dict[str, Any]:
    """Return the state of the security code; see :meth:`Backend.security_status`."""
    return _get().security_status()


def set_pin(new: str, old: str | None = None) -> dict[str, Any]:
    """Set or change the security code; see :meth:`Backend.set_pin`.

    Args:
        new: New code, 4-8 digits.
        old: Current code, required if one is set.

    Returns:
        Outcome, see :meth:`Backend._pin_result`.
    """
    return _get().set_pin(new, old)


def set_show_map(enabled: bool) -> bool:
    """Allow or forbid the map; see :meth:`Backend.set_show_map`.

    Args:
        enabled: False = never contact the map server.

    Returns:
        The stored choice.
    """
    return _get().set_show_map(enabled)


def set_cli_allowed(allowed: bool) -> dict[str, Any]:
    """Allow or forbid the command line; see :meth:`Backend.set_cli_allowed`.

    Args:
        allowed: True = store the password, weakly encrypted, for it.

    Returns:
        New state and error code.
    """
    return _get().set_cli_allowed(bool(allowed))


def api_log_status() -> dict[str, Any]:
    """Return the state of the API log; see :meth:`Backend.api_log_status`."""
    return _get().api_log_status()


def set_api_log(enabled: bool) -> dict[str, Any]:
    """Switch the API log; see :meth:`Backend.set_api_log`.

    Args:
        enabled: True = write the log.

    Returns:
        New state of the log.
    """
    return _get().set_api_log(enabled)


def clear_api_log() -> dict[str, Any]:
    """Delete the API log; see :meth:`Backend.clear_api_log`."""
    return _get().clear_api_log()


def clear_pin(old: str) -> dict[str, Any]:
    """Remove the security code; see :meth:`Backend.clear_pin`.

    Args:
        old: Current code.

    Returns:
        Outcome, see :meth:`Backend._pin_result`.
    """
    return _get().clear_pin(old)


def logout() -> None:
    """Log out; see :meth:`Backend.logout`."""
    _get().logout()


def shutdown() -> None:
    """Stop the backend if it was started; see :meth:`Backend.shutdown`."""
    if _backend is not None:
        _backend.shutdown()
