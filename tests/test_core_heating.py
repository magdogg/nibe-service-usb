from __future__ import annotations

import asyncio

import pytest

from test_core_fakes import FakeClock, FakePump, make_config, make_state

from nibe_service_usb.core.errors import CommandError
from nibe_service_usb.core.heating import HeatingController


def make(tmp_path, method="ram"):
    pump = FakePump({40940: -100})
    config = make_config(
        tmp_path,
        heating={
            "dm_write_method": method,
            "dm_push_interval": 0.05,
        },
    )
    clock = FakeClock(10_000.0)
    state, bus, rec = make_state(clock=clock)
    heating = HeatingController(config, pump, state, clock=clock)

    return heating, pump, state, rec


@pytest.mark.parametrize("method", ["ram", "register"])
@pytest.mark.parametrize("online", [True, False])
async def test_start_is_passive(tmp_path, method, online):
    heating, pump, state, rec = make(tmp_path, method)

    if not online:
        pump.go_offline()

    pump.calls.clear()

    await heating.start()

    try:
        assert pump.calls == []
        assert pump.writes == []
        assert heating._task is None
        assert state.heating.mode == "auto"
        assert state.heating.active is False
    finally:
        await heating.stop()


@pytest.mark.parametrize("method", ["ram", "register"])
@pytest.mark.parametrize("mode", ["auto", "enable", "disable", "turbo"])
@pytest.mark.parametrize("online", [True, False])
async def test_all_control_requests_rejected(tmp_path, method, mode, online):
    heating, pump, state, rec = make(tmp_path, method)

    if not online:
        pump.go_offline()

    pump.calls.clear()

    await heating.start()

    try:
        with pytest.raises(CommandError) as exc:
            await heating.set_mode(mode)

        assert exc.value.code == "read_only"
        assert pump.calls == []
        assert pump.writes == []
        assert state.heating.mode == "auto"
        assert state.heating.active is False
        assert state.heating.target_dm is None
        assert state.heating.next_push is None
        assert heating._task is None
    finally:
        await heating.stop()


@pytest.mark.parametrize("method", ["ram", "register"])
@pytest.mark.parametrize("mode", ["auto", "enable", "disable"])
async def test_reconnect_is_passive(tmp_path, method, mode):
    heating, pump, state, rec = make(tmp_path, method)

    await heating.start()

    try:
        # Simulate an unexpected internal control state.
        state.heating.mode = mode

        pump.go_offline()
        await pump.set_online(True)
        pump.calls.clear()

        await heating.on_pump_online()

        assert pump.calls == []
        assert pump.writes == []
        assert heating._task is None
        assert state.heating.active is False
    finally:
        await heating.stop()


@pytest.mark.parametrize("method", ["ram", "register"])
@pytest.mark.parametrize("value", [-2000, -100, -1, 0, 100])
async def test_direct_writes_rejected(tmp_path, method, value):
    heating, pump, state, rec = make(tmp_path, method)

    with pytest.raises(CommandError) as exc:
        await heating._write(value)

    assert exc.value.code == "read_only"
    assert pump.calls == []
    assert pump.writes == []
    assert pump.registers[40940] == -100


@pytest.mark.parametrize("method", ["ram", "register"])
async def test_no_background_control_timer(tmp_path, method):
    heating, pump, state, rec = make(tmp_path, method)

    await heating.start()

    try:
        for mode in ("enable", "disable", "auto"):
            with pytest.raises(CommandError) as exc:
                await heating.set_mode(mode)

            assert exc.value.code == "read_only"

        await asyncio.sleep(0.2)

        assert heating._task is None
        assert pump.calls == []
        assert pump.writes == []
    finally:
        await heating.stop()


@pytest.mark.parametrize("method", ["ram", "register"])
async def test_stop_is_passive_and_idempotent(tmp_path, method):
    heating, pump, state, rec = make(tmp_path, method)

    await heating.start()
    await heating.stop()
    await heating.stop()

    assert heating._task is None
    assert pump.calls == []
    assert pump.writes == []
