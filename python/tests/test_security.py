import json
import stat

import pytest

from wattfish.security import (
    PinDamagedError,
    PinInvalidError,
    PinLockedError,
    PinRequiredError,
    PinStore,
    PinWrongError,
)


class Clock:
    def __init__(self):
        """Start at a fixed time."""
        self.now = 1000.0

    def __call__(self):
        """Return the simulated time in epoch seconds."""
        return self.now


@pytest.fixture
def store(tmp_path):
    """Empty code store with a simulated clock (``clock_obj``)."""
    clock = Clock()
    s = PinStore(tmp_path / "security.json", clock=clock)
    s.clock_obj = clock
    return s


def test_no_code_means_no_check(store):
    """Without a code everything is allowed."""
    assert not store.is_set()
    store.verify(None)


def test_code_is_hashed_and_private(store):
    """Only a hash is stored (mode 0600), and the code is required."""
    store.set_pin("4711")
    raw = store.path.read_text()
    assert "4711" not in raw and "hash" in json.loads(raw)
    assert stat.S_IMODE(store.path.stat().st_mode) == 0o600
    store.verify("4711")
    with pytest.raises(PinRequiredError):
        store.verify("")


@pytest.mark.parametrize("bad", ["123", "123456789", "12a4", "", None])
def test_invalid_codes(store, bad):
    """Codes must have 4-8 digits.

    Args:
        store: Fixture.
        bad: Code to be refused.
    """
    with pytest.raises(PinInvalidError):
        store.set_pin(bad)


def test_change_and_clear_need_old_code(store):
    """Changing and removing the code need the current one."""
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
    """The lock grows from 30 s to 15 min and ends with a correct code."""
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


@pytest.mark.parametrize("content", [
    b"", b"{}", b"null", b"\xff\xfe", b'{"salt": "ab', b'{"salt": "zz", "hash": "00"}',
    b'{"salt": "00", "hash": "00", "iterations": 0}', b'{"hash": "00"}',
])
def test_damaged_file_blocks(store, content):
    """A damaged file counts as "code set" and accepts no code.

    Args:
        store: Fixture.
        content: Damaged content.
    """
    store.path.write_bytes(content)
    assert store.status() == {"pin_set": True, "locked_seconds": 0}
    for action in (lambda: store.verify("4711"), lambda: store.set_pin("4711", "4711"),
                   lambda: store.clear("4711")):
        with pytest.raises(PinDamagedError):
            action()
    assert store.reset_if_damaged() is True
    assert not store.is_set() and store.reset_if_damaged() is False


def test_reset_keeps_valid_code(store):
    """A login must not remove a code that works."""
    store.set_pin("4711")
    assert store.reset_if_damaged() is False
    store.verify("4711")
