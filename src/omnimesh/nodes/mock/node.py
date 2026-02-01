"""Mock node implementations for testing.

These nodes simulate access and backbone nodes for testing purposes,
with scriptable message injection capabilities.
"""

import asyncio
from omnimesh.messaging.omnimesh import AccessLayerMessage, BackboneMessage
from omnimesh.nodes.node import AccessNode, BackboneNode


class MockAccessNode(AccessNode):
    """Mock access node for testing.

    Supports scriptable message injection at specific timestamps.
    """

    def __repr__(self) -> str:
        return (
            f"MockAccessNode(running={self._running}, "
            f"script_entries={len(self._script)}, "
            f"sent_messages={len(self.sent_messages)})"
        )

    def initialize(self) -> None:
        self._logger.info("MockAccessNode initialized")
        self._trigger_handle: asyncio.Handle | asyncio.TimerHandle | None = None
        self._script: dict[int, AccessLayerMessage] = {}
        self._start_time: float = 0.0
        self.sent_messages: list[AccessLayerMessage] = []

    async def _on_start(self) -> None:
        if self._script:
            self._start_time = self._event_loop.time()
            asyncio.create_task(self.tick_script())

    async def _on_stop(self) -> None:
        if self._trigger_handle:
            self._trigger_handle.cancel()
            self._trigger_handle = None

    async def tick_script(self) -> None:
        """Process script entries and inject messages at scheduled times."""
        for timestamp in sorted(self._script.keys()):
            if timestamp <= self._event_loop.time() - self._start_time:
                message = self._script[timestamp]
                self._logger.debug(f"Injecting scripted message at t={timestamp}: {message}")
                if self._message_handler:
                    await self._message_handler(message)
                del self._script[timestamp]
            else:
                break
        self._event_loop.call_later(1, lambda: asyncio.ensure_future(self.tick_script()))

    def set_mock_script(self, script: dict[int, AccessLayerMessage]) -> None:
        """Set the script of messages to inject.

        Args:
            script: Dictionary mapping timestamps to messages to inject
        """
        self._script = script
        self._logger.debug(f"Mock script set with {len(script)} entries")

    async def send_access_layer_message(self, message: AccessLayerMessage) -> None:
        """Record a sent message for test verification."""
        self._logger.info(f"MockAccessNode sending message: {message}")
        self.sent_messages.append(message)


class MockBackboneNode(BackboneNode):
    """Mock backbone node for testing.

    Supports scriptable message injection at specific timestamps.
    """

    def __repr__(self) -> str:
        return (
            f"MockBackboneNode(running={self._running}, "
            f"script_entries={len(self._script)}, "
            f"sent_messages={len(self.sent_messages)})"
        )

    def initialize(self) -> None:
        self._logger.info("MockBackboneNode initialized")
        self._trigger_handle: asyncio.Handle | asyncio.TimerHandle | None = None
        self._script: dict[int, BackboneMessage] = {}
        self._start_time: float = 0.0
        self.sent_messages: list[tuple[BackboneMessage, int]] = []

    async def _on_start(self) -> None:
        if self._script:
            self._start_time = self._event_loop.time()
            asyncio.create_task(self.tick_script())

    async def _on_stop(self) -> None:
        if self._trigger_handle:
            self._trigger_handle.cancel()
            self._trigger_handle = None

    async def tick_script(self) -> None:
        """Process script entries and inject messages at scheduled times."""
        for timestamp in sorted(self._script.keys()):
            if timestamp <= self._event_loop.time() - self._start_time:
                message = self._script[timestamp]
                self._logger.debug(f"Injecting scripted message at t={timestamp}: {message}")
                if self._message_handler:
                    await self._message_handler(message)
                del self._script[timestamp]
            else:
                break
        self._event_loop.call_later(1, lambda: asyncio.ensure_future(self.tick_script()))

    def set_mock_script(self, script: dict[int, BackboneMessage]) -> None:
        """Set the script of messages to inject.

        Args:
            script: Dictionary mapping timestamps to messages to inject
        """
        self._script = script
        self._logger.debug(f"Mock script set with {len(script)} entries")

    async def send_backbone_message(self, message: BackboneMessage, destination_node: int) -> None:
        """Record a sent message for test verification."""
        self._logger.info(f"MockBackboneNode sending message: {message} to node {destination_node}")
        self.sent_messages.append((message, destination_node))
