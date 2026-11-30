"""NibePI: passive heating controller compatibility interface."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable

from nibe_service_usb.config import Config
from nibe_service_usb.core.errors import CommandError
from nibe_service_usb.core.safety import Guards
from nibe_service_usb.core.state import State
from nibe_service_usb.pump.interface import PumpClient

logger = logging.getLogger(__name__)


class HeatingController:
    """Read-only compatibility interface without pump communication."""

    def __init__(
        self,
        config: Config,
        pump: PumpClient,
        state: State,
        *,
        clock: Callable[[], float] = time.time,
        guards: Guards | None = None,
    ) -> None:
        self._task = None

    async def start(self) -> None:
        logger.info("NibePI: heating control disabled")

    async def stop(self) -> None:
        """No background control tasks to stop."""

    async def set_mode(self, mode: str) -> dict:
        raise CommandError("read_only", "NibePI: heating control is disabled")

    async def on_pump_online(self) -> None:
        """Reconnect without changing pump settings."""

    async def _write(self, value: int) -> None:
        raise CommandError("read_only", "NibePI: degree-minute writes are disabled")
