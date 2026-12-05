"""Headless entry point (``wattfish-cli``) — used by timers and for testing.

    wattfish-cli login --username you@example.com [--region mg_eu]
    wattfish-cli status [--fresh]
    wattfish-cli exec '{"type": "climate", "on": true, "temperature_c": 21}'
    wattfish-cli pin set|change|clear
    wattfish-cli log on|off|clear|status
    wattfish-cli schedules
    wattfish-cli run-schedule <id>

Uses the same configuration, providers and command objects as the app.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import logging
import sys
import time

from wattfish import apilog, providers
from wattfish.config import AppConfig, ConfigStore, migrate_legacy_config
from wattfish.core.commands import command_from_dict
from wattfish.core.errors import ConfigurationError, ProviderError
from wattfish.core.schedule import ScheduleStore
from wattfish.security import PinLockedError, PinStore


async def _with_provider(store: ConfigStore, func):  # noqa: ANN001, ANN202
    config = store.load()
    if not config.is_complete or not config.vehicle_id:
        raise ConfigurationError("App is not configured - log in via the app first")
    provider = providers.create(config.provider, config.settings)
    try:
        await provider.login()
        return await func(provider, config.vehicle_id)
    finally:
        await provider.close()


async def _status(store: ConfigStore, fresh: bool) -> int:
    async def run(provider, vid):  # noqa: ANN001, ANN202
        return await provider.get_status(vid, fresh=fresh)

    status = await _with_provider(store, run)
    print(json.dumps(status.to_dict(), indent=2))
    return 0


def _pins(store: ConfigStore) -> PinStore:
    return PinStore(store.directory / "security.json")


async def _exec(store: ConfigStore, raw: str, pin: str | None) -> int:
    command = command_from_dict(json.loads(raw))
    pins = _pins(store)
    if command.security_relevant and pins.is_set():
        pins.verify(pin or getpass.getpass("Security code: "))
    await _with_provider(store, lambda p, vid: command.run(p, vid))
    print(f"{command.type}: ok")
    return 0


async def _login(store: ConfigStore, provider_id: str, settings: dict) -> int:
    provider = providers.create(provider_id, settings)
    try:
        await provider.login()
        vehicles = await provider.list_vehicles()
    finally:
        await provider.close()
    for v in vehicles:
        print(f"{v.id}  {v.name}  {v.brand or ''} {v.model or ''}")
    config = AppConfig(provider=provider_id, settings=settings,
                       vehicle_id=vehicles[0].id if len(vehicles) == 1 else "")
    store.save(config)
    print(f"saved to {store.path}")
    return 0


async def _run_schedule(store: ConfigStore, schedule_id: str) -> int:
    schedules = ScheduleStore(store.schedules_path)
    schedule = schedules.get(schedule_id)
    if schedule is None:
        print(f"unknown schedule {schedule_id}", file=sys.stderr)
        return 2
    if not schedule.enabled:
        return 0

    async def run(provider, vid):  # noqa: ANN001, ANN202
        for command in schedule.commands:
            await command.run(provider, schedule.vehicle_id or vid)

    result = "ok"
    try:
        await _with_provider(store, run)
    except ProviderError as exc:
        result = exc.code
        raise
    finally:
        schedule.last_run = int(time.time())
        schedule.last_result = result
        if not schedule.weekdays:  # one-shot timer
            schedule.enabled = False
        schedules.upsert(schedule)
    return 0


def _pin_command(pins: PinStore, action: str) -> int:
    old = None
    if pins.is_set():
        old = getpass.getpass("Current security code: ")
    elif action != "set":
        print("no security code set", file=sys.stderr)
        return 1
    if action == "clear":
        pins.clear(old)
        print("security code removed")
        return 0
    new = getpass.getpass("New security code (4-8 digits): ")
    if getpass.getpass("Repeat new security code: ") != new:
        print("codes do not match", file=sys.stderr)
        return 1
    pins.set_pin(new, old)
    print("security code saved")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="wattfish-cli")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_login = sub.add_parser("login", help="log in and store the configuration")
    p_login.add_argument("--provider", default="saic")
    p_login.add_argument("--username", required=True)
    p_login.add_argument("--region", default="mg_eu")
    p_status = sub.add_parser("status", help="print vehicle status as JSON")
    p_status.add_argument("--fresh", action="store_true", help="wake the car")
    p_exec = sub.add_parser("exec", help="run a command given as JSON")
    p_exec.add_argument("command")
    p_exec.add_argument("--pin", help="security code (asked for if needed and omitted)")
    p_log = sub.add_parser("log", help="API log of the library communication")
    p_log.add_argument("action", choices=["on", "off", "clear", "status"])
    p_pin = sub.add_parser("pin", help="manage the security code for unlock/tailgate")
    p_pin.add_argument("action", choices=["set", "change", "clear"])
    sub.add_parser("schedules", help="list stored timers")
    sub.add_parser("migrate", help="take over the configuration of MG4App (<= 0.2.0)")
    p_run = sub.add_parser("run-schedule", help="execute a stored timer")
    p_run.add_argument("schedule_id")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.WARNING)

    store = ConfigStore()
    apilog.configure(store.load_preferences()["api_log"])
    try:
        if args.cmd == "login":
            settings = {"username": args.username, "region": args.region,
                        "password": getpass.getpass("Password: ")}
            return asyncio.run(_login(store, args.provider, settings))
        if args.cmd == "status":
            return asyncio.run(_status(store, args.fresh))
        if args.cmd == "exec":
            return asyncio.run(_exec(store, args.command, args.pin))
        if args.cmd == "log":
            if args.action in ("on", "off"):
                store.save_preferences(api_log=args.action == "on")
                apilog.configure(args.action == "on")
            elif args.action == "clear":
                apilog.clear()
            info = apilog.status()
            print(f"API log: {'on' if info['enabled'] else 'off'}, {info['path']} ({info['size']} bytes)")
            return 0
        if args.cmd == "pin":
            return _pin_command(_pins(store), args.action)
        if args.cmd == "migrate":
            copied = migrate_legacy_config(store.directory)
            print("migrated: " + (", ".join(copied) if copied else "nothing to do"))
            return 0
        if args.cmd == "schedules":
            items = ScheduleStore(store.schedules_path).load()
            print(json.dumps([s.to_dict() for s in items], indent=2))
            return 0
        return asyncio.run(_run_schedule(store, args.schedule_id))
    except PinLockedError as exc:
        print(f"error [{exc.code}]: locked for {exc.seconds} s", file=sys.stderr)
        return 1
    except ProviderError as exc:
        print(f"error [{exc.code}]: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
