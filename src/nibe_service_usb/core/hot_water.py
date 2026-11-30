"""NibePI: passive hot water and periodic increase monitoring."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any

from nibe_service_usb.config import Config
from nibe_service_usb.core.errors import CommandError
from nibe_service_usb.core.poller import SensorPoller
from nibe_service_usb.core.state import State
from nibe_service_usb.pump.interface import PumpClient


class HotWaterController:
    def __init__(
        self,
        config: Config,
        pump: PumpClient,
        state: State,
        poller: SensorPoller,
        *,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        monotonic: Callable[[], float] = time.monotonic,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.config = config
        self.state = state
        self.poller = poller
        poller.on_polled.append(self.refresh_periodic_status)

    # ------------------------------------------------------------------ status

    def _fresh_value(self, name: str) -> Any:
        """NibePI: reject missing or stale sensor readings."""
        age = self.state.sensor_age(name)
        max_age = 3 * self.config.poll.fast_interval

        if age is None or age < 0 or age >= max_age:
            return None

        return self.state.get(name)

    async def refresh_periodic_status(self) -> None:
        """Update ``state.hot_water`` from the sensor values (called after each poll)."""
        hw = self.state.hot_water
        pi = hw.periodic_increase
        before = (
            hw.mode,
            hw.effective_mode,
            hw.reason,
            pi.running,
            pi.remaining_seconds,
            pi.hold,
            pi.enabled,
        )
        hw.mode = self._fresh_value("hw_comfort")
        effective = self._fresh_value("hw_mode")
        hw.effective_mode = effective
        hw.reason = self._fresh_value("hw_reason")
        # NibePI: register-based periodic increase indication.
        # Effective mode is not a verified replacement for the RAM timer.
        if effective == "periodic":
            pi.running = True
        elif effective in ("off", "eco", "normal", "lux"):
            pi.running = False
        else:
            pi.running = None

        # No firmware-dependent RAM reads.
        pi.remaining_seconds = None

        hold = self._fresh_value("pi_hold")
        if pi.running is False:
            pi.hold = False
        elif pi.running is True and hold is not None:
            pi.hold = bool(hold)
        else:
            pi.hold = None

        enabled = self._fresh_value("pi_enabled")
        pi.enabled = None if enabled is None else bool(enabled)
        if (
            hw.mode,
            hw.effective_mode,
            hw.reason,
            pi.running,
            pi.remaining_seconds,
            pi.hold,
            pi.enabled,
        ) != before:
            await self.state.status_changed()

    # ------------------------------------------------------------------ comfort mode

    async def set_mode(self, mode: str) -> dict:
        """NibePI: reject all hot water control requests."""
        raise CommandError("read_only", "NibePI: hot water control is disabled")

    # ------------------------------------------------------------------ periodic increase

    async def _read_timer(self) -> int:
        """NibePI: reject firmware-dependent RAM reads."""
        raise CommandError("read_only", "NibePI: RAM timer reads are disabled")

    async def trigger_periodic_increase(self) -> dict:
        """NibePI: reject all periodic increase trigger requests."""
        raise CommandError("read_only", "NibePI: periodic increase control is disabled")

    async def _trigger(self) -> dict:
        """NibePI: reject direct internal trigger requests."""
        raise CommandError("read_only", "NibePI: periodic increase control is disabled")

    async def _after_start(self) -> None:
        """NibePI: reject RAM-based post-trigger refresh."""
        raise CommandError("read_only", "NibePI: RAM refresh is disabled")
