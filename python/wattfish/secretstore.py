"""Protected storage of the password with Sailfish Secrets.

Uses Jolla's C library ``libsailfishsecretscrypto`` via ctypes. The QML module
of Sailfish Secrets can store a secret but not read it again, because QML
cannot create a secret identifier.

The collection is encrypted, bound to the device lock and readable only by the
app that created it. After a restart of the phone the system asks once for the
device lock before the content can be read. The calls block until the user has
answered, so they must not run on the UI or asyncio thread.
"""

from __future__ import annotations

import ctypes as C
import threading
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable

LIBRARY = "libsailfishsecretscrypto.so.0"
# Both names appear in the system's question to the user ("... wants to retrieve
# secret Password from collection Wattfish ..."), its text cannot be changed.
# New names mean that all users have to log in again.
COLLECTION = "Wattfish"
NAME = "Password"

_PLUGIN = b"plugin.encryptedstorage.default"
_NO_INTERACTION = 0        # error instead of a question
_SYSTEM_INTERACTION = 1    # the system may ask for the device lock
_KEEP_UNLOCKED = 0         # ask only once after each restart
_OWNER_ONLY = 0            # no access for other apps
_PROMPT_TIMEOUT = 180_000  # ms to answer the system's question (GLib default: 25 s)

# SfSecretsError values
_INVALID_SECRET = 40       # no such secret
_INVALID_COLLECTION = 43   # no such collection
_COLLECTION_EXISTS = 46
_COLLECTION_LOCKED = 60    # would have to ask, but must not

_P, _S = C.c_void_p, C.c_char_p
_READY = C.CFUNCTYPE(None, _P, _P, _P)


class SecretsError(Exception):
    """The secret could not be read or changed.

    Attributes:
        code: SfSecretsError value if the service refused, else None
            (library missing, service not running, timeout).
    """

    def __init__(self, message: str, code: int | None = None) -> None:
        """Create the error.

        Args:
            message: Technical description, never contains the secret.
            code: See the class description.
        """
        super().__init__(message)
        self.code = code


class SecretsLockedError(SecretsError):
    """The user has to release the storage first (once after each restart)."""


class _GError(C.Structure):
    """GLib's error structure."""

    _fields_ = [("domain", C.c_uint32), ("code", C.c_int), ("message", _S)]


class _Library:
    """The C libraries with the signatures of the functions used here."""

    def __init__(self) -> None:
        """Load the libraries.

        Raises:
            OSError: A library is missing.
            AttributeError: A library lacks a function.
        """
        self.glib = C.CDLL("libglib-2.0.so.0")
        self.gobject = C.CDLL("libgobject-2.0.so.0")
        self.gio = C.CDLL("libgio-2.0.so.0")
        self.secrets = C.CDLL(LIBRARY)

        # Needed for every function: ctypes would cut 64 bit pointers otherwise
        glib = {
            "g_main_context_new": (_P,),
            "g_main_context_push_thread_default": (None, _P),
            "g_main_context_pop_thread_default": (None, _P),
            "g_main_context_unref": (None, _P),
            "g_main_context_iteration": (C.c_int, _P, C.c_int),
            "g_quark_to_string": (_S, C.c_uint32),
            "g_error_free": (None, _P),
            "g_bytes_new": (_P, _S, C.c_size_t),
            "g_bytes_get_data": (_P, _P, C.POINTER(C.c_size_t)),
            "g_bytes_unref": (None, _P),
        }
        gobject = {"g_object_ref": (_P, _P), "g_object_unref": (None, _P)}
        gio = {"g_dbus_proxy_set_default_timeout": (None, _P, C.c_int)}
        error = C.POINTER(C.POINTER(_GError))
        end = (_P, _READY, _P)  # GCancellable, callback, user data
        manager = "sf_secrets_manager_"
        secrets = {
            "sf_secrets_secret_get_type": (C.c_size_t,),
            "_sf_secrets_manager_get_dbus_proxy": (_P, _P),
            manager + "new": (None, *end),
            manager + "new_finish": (_P, _P, error),
            manager + "create_collection":
                (None, _P, _S, _S, _S, _S, C.c_int, C.c_int, *end),
            manager + "create_collection_finish": (C.c_int, _P, error),
            manager + "set_secret": (None, _P, _P, *end),
            manager + "set_secret_finish": (C.c_int, _P, error),
            manager + "get_secret": (None, _P, _S, _S, _S, *end),
            manager + "get_secret_finish": (_P, _P, error),
            manager + "delete_secret_by_name": (None, _P, _S, _S, _S, *end),
            manager + "delete_secret_finish": (C.c_int, _P, error),
        }
        for library, signatures in ((self.glib, glib), (self.gobject, gobject),
                                    (self.gio, gio), (self.secrets, secrets)):
            for name, (result, *args) in signatures.items():
                function = getattr(library, name)
                function.restype, function.argtypes = result, args
        # variable number of arguments: every call passes ctypes values
        self.gobject.g_object_new.restype = _P
        self.gobject.g_object_set.restype = None
        self.gobject.g_object_get.restype = None


class SecretStore:
    """Reads and writes the app's only secret, a text."""

    def __init__(self) -> None:
        """Create the store; libraries and service are used on first access."""
        self._library: _Library | None = None
        self._lock = threading.Lock()  # one access at a time

    # ---- public functions (blocking) ----------------------------------------
    def read(self, ask: bool) -> str | None:
        """Read the secret.

        Args:
            ask: True = the system may ask for the device lock, False = never.

        Returns:
            The text, or None if nothing is stored.

        Raises:
            SecretsLockedError: ``ask`` is False, but the question is necessary.
            SecretsError: Not released by the user or service not available.
        """
        try:
            return self._connected(self._read, ask)
        except SecretsError as exc:
            if exc.code == _COLLECTION_LOCKED and not ask:
                raise SecretsLockedError(str(exc), exc.code) from exc
            if exc.code in (_INVALID_SECRET, _INVALID_COLLECTION):
                return None
            raise

    def write(self, value: str) -> None:
        """Store the secret, replacing an older one.

        Args:
            value: Text to store.

        Raises:
            SecretsError: Not released by the user or service not available.
        """
        self._connected(lambda ctx, manager: self._write(ctx, manager, value.encode()))

    def delete(self) -> None:
        """Delete the secret if there is one.

        Raises:
            SecretsError: Not released by the user or service not available.
        """
        self._connected(self._delete)

    # ---- implementation -------------------------------------------------------
    def _connected(self, work: Callable[[int, int], Any], ask: bool = True) -> Any:
        """Run ``work`` with a connection to the service.

        Args:
            work: Called as ``work(ctx, manager)`` with the GLib main context of
                this thread and the connected SfSecretsManager.
            ask: Whether the system may ask the user.

        Returns:
            The result of ``work``.

        Raises:
            SecretsError: See :meth:`read`.
        """
        with self._lock:
            if self._library is None:
                try:
                    self._library = _Library()
                except (OSError, AttributeError) as exc:
                    raise SecretsError(f"Sailfish Secrets not available: {exc}") from exc
            lib = self._library
            ctx = lib.glib.g_main_context_new()
            lib.glib.g_main_context_push_thread_default(ctx)
            manager = None
            try:
                manager = self._call(ctx, "new")
                lib.gobject.g_object_set(_P(manager), _S(b"user-interaction-mode"),
                                         C.c_uint(_SYSTEM_INTERACTION if ask else _NO_INTERACTION),
                                         _P(None))
                proxy = lib.secrets._sf_secrets_manager_get_dbus_proxy(manager)
                lib.gio.g_dbus_proxy_set_default_timeout(proxy, _PROMPT_TIMEOUT)
                lib.gobject.g_object_unref(proxy)
                return work(ctx, manager)
            finally:
                if manager:
                    lib.gobject.g_object_unref(manager)
                lib.glib.g_main_context_pop_thread_default(ctx)
                lib.glib.g_main_context_unref(ctx)

    def _call(self, ctx: int, name: str, *args: Any, finish: str = "") -> Any:
        """Start an asynchronous library call and wait for its result.

        Args:
            ctx: GLib main context of this thread.
            name: Function name without ``sf_secrets_manager_``.
            args: Its parameters up to the GCancellable.
            finish: Name for the ``_finish`` function if it differs.

        Returns:
            The value of the ``_finish`` function.

        Raises:
            SecretsError: The call failed.
        """
        lib = self._library
        results: list[int] = []

        @_READY
        def ready(source: int, result: int, data: int) -> None:
            """Keep the result (GAsyncReadyCallback).

            Args:
                source: Object the call was started on, not used.
                result: GAsyncResult, only valid during the callback without
                    an own reference.
                data: User data, not used.
            """
            results.append(lib.gobject.g_object_ref(result))

        getattr(lib.secrets, f"sf_secrets_manager_{name}")(*args, None, ready, None)
        while not results:
            lib.glib.g_main_context_iteration(ctx, 1)
        error = C.POINTER(_GError)()
        value = getattr(lib.secrets, f"sf_secrets_manager_{finish or name}_finish")(
            results[0], C.byref(error))
        lib.gobject.g_object_unref(results[0])
        if not error:
            return value
        domain = (lib.glib.g_quark_to_string(error.contents.domain) or b"").decode()
        code = error.contents.code
        message = (error.contents.message or b"").decode(errors="replace")
        lib.glib.g_error_free(error)
        raise SecretsError(f"{name}: {domain} {code}: {message}",
                           code if domain.startswith("SfSecrets") else None)

    def _read(self, ctx: int, manager: int) -> str:
        """Read the secret.

        Args:
            ctx: GLib main context of this thread.
            manager: Connected SfSecretsManager.

        Returns:
            The text.
        """
        lib = self._library
        secret = self._call(ctx, "get_secret", manager, NAME.encode(),
                            COLLECTION.encode(), _PLUGIN)
        blob, size = _P(), C.c_size_t()
        try:
            lib.gobject.g_object_get(_P(secret), _S(b"data"), C.byref(blob), _P(None))
            if not blob:
                return ""
            data = lib.glib.g_bytes_get_data(blob, C.byref(size))
            return C.string_at(data, size.value).decode() if size.value else ""
        finally:
            if blob:
                lib.glib.g_bytes_unref(blob)
            lib.gobject.g_object_unref(secret)

    def _write(self, ctx: int, manager: int, data: bytes) -> None:
        """Replace the secret; the service cannot overwrite an existing one.

        Args:
            ctx: GLib main context of this thread.
            manager: Connected SfSecretsManager.
            data: Content to store.
        """
        lib = self._library
        try:
            # no authentication plugin = device lock; with one, the service
            # would ask for a separate passphrase
            self._call(ctx, "create_collection", manager, _PLUGIN, _PLUGIN, None,
                       COLLECTION.encode(), _KEEP_UNLOCKED, _OWNER_ONLY)
        except SecretsError as exc:
            if exc.code != _COLLECTION_EXISTS:
                raise
            self._delete(ctx, manager)
        blob = lib.glib.g_bytes_new(data, len(data))
        # floating reference, taken over by set_secret
        secret = lib.gobject.g_object_new(
            C.c_size_t(lib.secrets.sf_secrets_secret_get_type()),
            _S(b"name"), _S(NAME.encode()),
            _S(b"collection-name"), _S(COLLECTION.encode()),
            _S(b"plugin-name"), _S(_PLUGIN),
            _S(b"data"), _P(blob), _P(None))
        lib.glib.g_bytes_unref(blob)
        self._call(ctx, "set_secret", manager, secret)

    def _delete(self, ctx: int, manager: int) -> None:
        """Delete the secret, not the collection.

        Args:
            ctx: GLib main context of this thread.
            manager: Connected SfSecretsManager.
        """
        try:
            self._call(ctx, "delete_secret_by_name", manager, NAME.encode(),
                       COLLECTION.encode(), _PLUGIN, finish="delete_secret")
        except SecretsError as exc:
            if exc.code not in (_INVALID_SECRET, _INVALID_COLLECTION):
                raise
