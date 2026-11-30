from __future__ import annotations

import pytest

from test_core_fakes import FakeClock, FakePump, make_config, make_state

from nibe_service_usb.core.errors import CommandError
from nibe_service_usb.core.hot_water import HotWaterController
from nibe_service_usb.core.poller import SensorPoller
from nibe_service_usb.pump.registers import load_alarm_defs, load_sensor_defs


SENSORS = [s for s in load_sensor_defs(None) if s.ram is None]


def make(tmp_path, registers=None):
    pump = FakePump(registers)
    config = make_config(tmp_path)
    wall = FakeClock(5000.0)
    state, bus, rec = make_state(clock=wall)

    poller = SensorPoller(
        config,
        pump,
        state,
        SENSORS,
        alarms=load_alarm_defs(None),
        clock=wall,
    )

    hw = HotWaterController(
        config, pump, state, poller, clock=wall
    )

    return hw, pump, state, rec


@pytest.mark.parametrize("online", [True, False])
@pytest.mark.parametrize("mode", ["eco", "normal", "lux", "boost"])
async def test_all_comfort_requests_rejected(tmp_path, online, mode):
    hw, pump, state, rec = make(tmp_path, {47041: 1})

    if not online:
        pump.go_offline()

    pump.calls.clear()

    with pytest.raises(CommandError) as exc:
        await hw.set_mode(mode)

    assert exc.value.code == "read_only"
    assert pump.calls == []
    assert pump.writes == []
    assert pump.registers[47041] == 1


@pytest.mark.parametrize("online", [True, False])
@pytest.mark.parametrize("enabled", [0, 1])
@pytest.mark.parametrize(
    "method",
    [
        "trigger_periodic_increase",
        "_trigger",
        "_read_timer",
        "_after_start",
    ],
)
async def test_periodic_control_rejected(
    tmp_path, online, enabled, method
):
    hw, pump, state, rec = make(tmp_path, {47050: enabled})

    if not online:
        pump.go_offline()

    pump.calls.clear()

    with pytest.raises(CommandError) as exc:
        await getattr(hw, method)()

    assert exc.value.code == "read_only"
    assert pump.calls == []
    assert pump.writes == []
    assert pump.registers[47050] == enabled


async def test_initial_status_is_unknown(tmp_path):
    hw, pump, state, rec = make(tmp_path)

    await hw.refresh_periodic_status()

    pi = state.hot_water.periodic_increase

    assert pi.running is None
    assert pi.remaining_seconds is None
    assert pi.hold is None
    assert pi.enabled is None
    assert pump.calls == []
    assert pump.writes == []


@pytest.mark.parametrize(
    ("mode", "running"),
    [
        ("off", False),
        ("eco", False),
        ("normal", False),
        ("lux", False),
        ("periodic", True),
        ("unknown_99", None),
        (None, None),
    ],
)
async def test_effective_mode_indication(tmp_path, mode, running):
    hw, pump, state, rec = make(tmp_path)

    if mode is not None:
        state.set_sensor("hw_mode", mode, 5000.0)

    await hw.refresh_periodic_status()

    pi = state.hot_water.periodic_increase

    assert pi.running is running
    assert pi.remaining_seconds is None
    assert pump.calls == []
    assert pump.writes == []


@pytest.mark.parametrize(
    ("mode", "hold", "expected"),
    [
        ("periodic", True, True),
        ("periodic", False, False),
        ("periodic", None, None),
        ("normal", True, False),
        ("normal", False, False),
        (None, True, None),
        (None, False, None),
        (None, None, None),
    ],
)
async def test_hold_phase(tmp_path, mode, hold, expected):
    hw, pump, state, rec = make(tmp_path)

    if mode is not None:
        state.set_sensor("hw_mode", mode, 5000.0)

    if hold is not None:
        state.set_sensor("pi_hold", hold, 5000.0)

    await hw.refresh_periodic_status()

    assert state.hot_water.periodic_increase.hold is expected
    assert pump.calls == []
    assert pump.writes == []


@pytest.mark.parametrize("enabled", [True, False, None])
async def test_periodic_enabled_status(tmp_path, enabled):
    hw, pump, state, rec = make(tmp_path)

    if enabled is not None:
        state.set_sensor("pi_enabled", enabled, 5000.0)

    await hw.refresh_periodic_status()

    assert state.hot_water.periodic_increase.enabled is enabled
    assert pump.calls == []
    assert pump.writes == []


async def test_poller_updates_status_without_ram(tmp_path):
    hw, pump, state, rec = make(
        tmp_path,
        {
            47050: 1,
            43014: 0,
            43109: 3,
            47041: 2,
            40313: 0,
        },
    )

    await hw.poller.poll_now()

    pi = state.hot_water.periodic_increase

    assert pi.running is True
    assert pi.remaining_seconds is None
    assert pi.hold is False
    assert pi.enabled is True

    assert state.hot_water.mode == "lux"
    assert state.hot_water.effective_mode == "periodic"
    assert state.hot_water.reason == "comfort"

    assert rec.of("status_changed")
    assert not [c for c in pump.calls if c[0] == "read_ram"]
    assert pump.writes == []

    # The pump enters the hold phase.
    pump.registers[43014] = 1

    await hw.poller.poll_now()

    assert pi.running is True
    assert pi.hold is True
    assert pi.remaining_seconds is None

    # The pump returns to normal mode.
    pump.registers[43109] = 1

    await hw.poller.poll_now()

    assert pi.running is False
    assert pi.hold is False
    assert pi.remaining_seconds is None

    assert not [c for c in pump.calls if c[0] == "read_ram"]
    assert pump.writes == []


@pytest.mark.parametrize(
    ("age", "valid"),
    [
        (0, True),
        (179, True),
        (180, False),
        (181, False),
        (-1, False),
    ],
)
async def test_sensor_freshness(tmp_path, age, valid):
    hw, pump, state, rec = make(tmp_path)

    assert hw.config.poll.fast_interval == 60

    readings = {
        "hw_comfort": "normal",
        "hw_mode": "periodic",
        "hw_reason": "comfort",
        "pi_hold": True,
        "pi_enabled": True,
    }

    for name, value in readings.items():
        state.set_sensor(name, value, 5000.0 - age)

    await hw.refresh_periodic_status()

    status = state.hot_water
    pi = status.periodic_increase

    assert status.mode == ("normal" if valid else None)
    assert status.effective_mode == ("periodic" if valid else None)
    assert status.reason == ("comfort" if valid else None)
    assert pi.running is (True if valid else None)
    assert pi.hold is (True if valid else None)
    assert pi.enabled is (True if valid else None)
    assert pi.remaining_seconds is None

    assert pump.calls == []
    assert pump.writes == []


async def test_stale_status_recovers_with_fresh_readings(tmp_path):
    hw, pump, state, rec = make(tmp_path)

    readings = {
        "hw_comfort": "normal",
        "hw_mode": "periodic",
        "hw_reason": "comfort",
        "pi_hold": True,
        "pi_enabled": True,
    }

    for name, value in readings.items():
        state.set_sensor(name, value, 5000.0)

    await hw.refresh_periodic_status()

    status = state.hot_water
    pi = status.periodic_increase

    assert pi.running is True
    assert pi.hold is True
    assert pi.enabled is True

    # Readings become stale.
    for name, value in readings.items():
        state.set_sensor(name, value, 4820.0)

    await hw.refresh_periodic_status()

    assert status.mode is None
    assert status.effective_mode is None
    assert status.reason is None
    assert pi.running is None
    assert pi.hold is None
    assert pi.enabled is None

    # Fresh readings restore the current status.
    for name, value in readings.items():
        state.set_sensor(name, value, 5000.0)

    await hw.refresh_periodic_status()

    assert status.mode == "normal"
    assert status.effective_mode == "periodic"
    assert status.reason == "comfort"
    assert pi.running is True
    assert pi.hold is True
    assert pi.enabled is True
    assert pi.remaining_seconds is None

    assert pump.calls == []
    assert pump.writes == []
