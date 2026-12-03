import json
import stat

import pytest

from wattfish.security import (
    PinInvalidError,
    PinLockedError,
    PinRequiredError,
    PinStore,
    PinWrongError,
)


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def store(tmp_path):
    clock = Clock()
    s = PinStore(tmp_path / "security.json", clock=clock)
    s.clock_obj = clock
    return s


def test_no_code_means_no_check(store):
    assert not store.is_set()
    store.verify(None)


def test_code_is_hashed_and_private(store):
    store.set_pin("4711")
    raw = store.path.read_text()
    assert "4711" not in raw and "hash" in json.loads(raw)
    assert stat.S_IMODE(store.path.stat().st_mode) == 0o600
    store.verify("4711")
    with pytest.raises(PinRequiredError):
        store.verify("")


@pytest.mark.parametrize("bad", ["123", "123456789", "12a4", "", None])
def test_invalid_codes(store, bad):
    with pytest.raises(PinInvalidError):
        store.set_pin(bad)


def test_change_and_clear_need_old_code(store):
    store.set_pin("1234")
    with pytest.raises(PinWrongError):
        store.set_pin("5678", old="0000")
    store.set_pin("5678", old="1234")
    store.verify("5678")
    with pytest.raises(PinRequiredError):
        store.clear(None)
    store.clear("5678")
    assert not store.is_set()


def test_lockout_doubles_and_resets(store):
    clock = store.clock_obj
    store.set_pin("1234")
    for _ in range(2):
        with pytest.raises(PinWrongError):
            store.verify("0000")
    expected = [30, 60, 120, 240, 480, 900, 900]
    for seconds in expected:
        with pytest.raises(PinLockedError) as exc:
            store.verify("0000")
        assert exc.value.seconds == seconds
        # still locked: even the right code is refused
        with pytest.raises(PinLockedError):
            store.verify("1234")
        clock.now += seconds
    store.verify("1234")
    assert store.status() == {"pin_set": True, "locked_seconds": 0}
    with pytest.raises(PinWrongError):  # counter reset -> free attempts again
        store.verify("0000")
