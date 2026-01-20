import asyncio
from omnimesh.messaging.omnimesh import AccessLayerMessage, BackboneMessage
from omnimesh.nodes.node import AccessNode, BackboneNode

class MockAccessNode(AccessNode):
    async def send_access_layer_message(self, message: AccessLayerMessage) -> None:
        self._logger.info(f"MockAccessNode sending message: {message}")

    def initialize(self):
        self._logger.info("MockAccessNode initialized")
        self._trigger_handle: asyncio.Handle | asyncio.TimerHandle = None
        self._script = {}
        self.sent_messages: list[tuple[AccessLayerMessage, int]] = []

    async def _on_start(self):
        if self._script:
            self._start_time = self._event_loop.time()
            asyncio.create_task(self.tick_script())

    async def _on_stop(self):
        if self._trigger_handle:
            self._trigger_handle.cancel()
            self._trigger_handle = None

    async def tick_script(self) -> None:
        for timestamp in sorted(self._script.keys()):
            if timestamp <= self._event_loop.time() - self._start_time:
                message = self._script[timestamp]
                if self._message_handler:
                    await self._message_handler(message)
                del self._script[timestamp]
            else:
                break
        self._event_loop.call_later(1, lambda: asyncio.ensure_future(self.tick_script()))

    def set_mock_script(self, script: dict[int, list[AccessLayerMessage]]) -> None:
        self._script = script

    async def send_access_layer_message(self, message: AccessLayerMessage) -> None:
        self._logger.info(f"MockAccessNode sending message: {message}")
        self.sent_messages.append(message)

class MockBackboneNode(BackboneNode):
    async def send_backbone_message(self, message: BackboneMessage) -> None:
        self._logger.info(f"MockBackboneNode sending message: {message}")

    def initialize(self):
        self._logger.info("MockBackboneNode initialized")
        self._trigger_handle: asyncio.Handle | asyncio.TimerHandle = None
        self._script = {}
        self.sent_messages: list[BackboneMessage] = []

    async def _on_start(self):
        if self._script:
            self._start_time = self._event_loop.time()
            asyncio.create_task(self.tick_script())

    async def _on_stop(self):
        if self._trigger_handle:
            self._trigger_handle.cancel()
            self._trigger_handle = None

    async def tick_script(self) -> None:
        for timestamp in sorted(self._script.keys()):
            if timestamp <= self._event_loop.time() - self._start_time:
                message = self._script[timestamp]
                if self._message_handler:
                    await self._message_handler(message)
                del self._script[timestamp]
            else:
                break
        self._event_loop.call_later(1, lambda: asyncio.ensure_future(self.tick_script()))

    def set_mock_script(self, script: dict[int, list[BackboneMessage]]) -> None:
        self._script = script

    async def send_backbone_message(self, message: BackboneMessage, destination_node: int) -> None:
        self._logger.info(f"MockBackboneNode sending message: {message}")
        self.sent_messages.append((message, destination_node))