from __future__ import annotations

import asyncio

from test_core_fakes import FakeClock, make_config, make_state, wait_for

from nibe_service_usb.core.watchdog import Watchdog


def make(tmp_path):
    config = make_config(tmp_path)
    mono = FakeClock(0.0)
    wall = FakeClock(1_760_000_000.0)
    state, bus, rec = make_state()

    dog = Watchdog(config, state, clock=mono, wall=wall)

    return dog, state, rec, mono, wall


async def test_timeout_marks_offline_and_publishes_status(tmp_path) -> None:
    dog, state, rec, mono, wall = make(tmp_path)

    assert state.watchdog.timeout == 300

    dog.heartbeat()
    mono.advance(300)
    await dog.check()

    assert state.watchdog.ha_alive is True

    mono.advance(1)
    wall.advance(301)
    await dog.check()

    assert state.watchdog.ha_alive is False
    assert state.watchdog.reverted_at is None
    assert rec.of("status_changed")[-1]["watchdog"]["ha_alive"] is False


async def test_heartbeat_keeps_it_alive(tmp_path) -> None:
    dog, state, rec, mono, wall = make(tmp_path)

    for _ in range(5):
        mono.advance(200)
        wall.advance(200)
        dog.heartbeat()
        await dog.check()

    assert state.watchdog.ha_alive is True
    assert state.watchdog.last_heartbeat == wall()
    assert state.watchdog.reverted_at is None


async def test_recovery_and_repeated_timeouts(tmp_path) -> None:
    dog, state, rec, mono, wall = make(tmp_path)

    for _ in range(3):
        rec.clear()
        dog.heartbeat()

        assert state.watchdog.ha_alive is True

        await asyncio.sleep(0)
        await wait_for(lambda: rec.of("status_changed"))

        assert rec.of("status_changed")[-1]["watchdog"]["ha_alive"] is True

        mono.advance(301)
        wall.advance(301)
        await dog.check()

        assert state.watchdog.ha_alive is False
        assert state.watchdog.reverted_at is None
        assert rec.of("status_changed")[-1]["watchdog"]["ha_alive"] is False


async def test_prolonged_outage_does_not_repeat_timeout(tmp_path) -> None:
    dog, state, rec, mono, wall = make(tmp_path)

    dog.heartbeat()
    await asyncio.sleep(0)
    await wait_for(lambda: rec.of("status_changed"))

    mono.advance(301)
    await dog.check()

    rec.clear()

    for _ in range(10):
        mono.advance(1000)
        await dog.check()

    assert state.watchdog.ha_alive is False
    assert state.watchdog.reverted_at is None
    assert not rec.of("status_changed")


async def test_no_timeout_before_first_heartbeat(tmp_path) -> None:
    dog, state, rec, mono, wall = make(tmp_path)

    assert state.watchdog.ha_alive is False

    mono.advance(10_000)
    await dog.check()

    assert state.watchdog.ha_alive is False
    assert state.watchdog.last_heartbeat is None
    assert state.watchdog.reverted_at is None
    assert not rec.of("status_changed")

    dog.heartbeat()
    assert state.watchdog.ha_alive is True

    mono.advance(301)
    await dog.check()

    assert state.watchdog.ha_alive is False
    assert state.watchdog.reverted_at is None


async def test_background_task_checks_periodically_and_stops(tmp_path) -> None:
    config = make_config(tmp_path)
    mono = FakeClock(0.0)
    state, bus, rec = make_state()

    dog = Watchdog(config, state, clock=mono, check_interval=0.01)

    await dog.start()

    try:
        dog.heartbeat()
        await asyncio.sleep(0.05)

        assert state.watchdog.ha_alive is True

        mono.advance(500)
        await wait_for(lambda: not state.watchdog.ha_alive)

        assert state.watchdog.reverted_at is None

    finally:
        await dog.stop()

    assert dog._task is None
