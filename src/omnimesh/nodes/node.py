from abc import ABC, abstractmethod
import logging
import asyncio
from typing import TYPE_CHECKING, Awaitable, Callable

from omnimesh.messaging.omnimesh import AccessLayerMessage, BackboneMessage

if TYPE_CHECKING:
    from omnimesh.cache import LocalNodeCache

class Node(ABC):
    """Abstract base class for all OmniMesh nodes.

    Provides common lifecycle management (start/stop) and logging.
    """

    def __init__(self):
        self._logger = logging.getLogger(__name__)
        self._event_loop: asyncio.AbstractEventLoop | None = None
        self._running = False
        super().__init__()
        self.initialize()
        self._logger.debug(f"Initialized node: {self!r}")

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(running={self._running})"

    def __str__(self) -> str:
        return f"{self.__class__.__name__}-{id(self)}"

    def initialize(self) -> None:
        pass

    async def start(self) -> None:
        self._logger.debug(f"Starting node [{self}]")
        self._event_loop = asyncio.get_event_loop()
        await self._on_start()
        self._logger.info(f"Node [{self}] started")
        self._running = True

    @abstractmethod
    async def _on_start(self) -> None:
        pass

    async def stop(self) -> None:
        self._logger.debug(f"Stopping node [{self}]")
        await self._on_stop()
        self._event_loop = None
        self._logger.info(f"Node [{self}] stopped")
        self._running = False

    @abstractmethod
    async def _on_stop(self) -> None:
        pass

class AccessNode(Node):
    """Abstract base class for access layer nodes.

    Access nodes connect to local mesh networks and forward eligible
    messages to the backbone.
    """

    _message_handler: Callable[[AccessLayerMessage], Awaitable[None]] | None = None
    _local_node_cache: "LocalNodeCache | None" = None

    def __init__(self):
        self._logger = logging.getLogger(__name__)
        super().__init__()

    def __repr__(self) -> str:
        return (
            f"{self.__class__.__name__}(running={self._running}, "
            f"has_handler={self._message_handler is not None})"
        )

    def set_message_handler(self, handler: Callable[[AccessLayerMessage], Awaitable[None]]) -> None:
        self._logger.debug(f"Setting message handler [{handler.__name__}] for AccessNode [{self}]")
        self._message_handler = handler

    def set_local_node_cache(self, cache: "LocalNodeCache") -> None:
        """Set the local node cache for tracking recently seen nodes.

        Args:
            cache: The LocalNodeCache instance to use
        """
        self._logger.debug(f"Setting local node cache for AccessNode [{self}]")
        self._local_node_cache = cache

    @abstractmethod
    async def send_access_layer_message(self, message: AccessLayerMessage) -> None:
        pass

class BackboneNode(Node):
    """Abstract base class for backbone layer nodes.

    Backbone nodes connect to the inter-bridge network and forward
    messages between bridges.
    """

    _message_handler: Callable[[BackboneMessage], Awaitable[None]] | None = None

    def __init__(self):
        self._logger = logging.getLogger(__name__)
        super().__init__()

    def __repr__(self) -> str:
        return (
            f"{self.__class__.__name__}(running={self._running}, "
            f"has_handler={self._message_handler is not None})"
        )

    def set_message_handler(self, handler: Callable[[BackboneMessage], Awaitable[None]]) -> None:
        self._logger.debug(f"Setting message handler [{handler.__name__}] for BackboneNode [{self}]")
        self._message_handler = handler

    @abstractmethod
    async def send_backbone_message(self, message: BackboneMessage, destination_node: int) -> None:
        pass

