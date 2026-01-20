
import asyncio
from dataclasses import dataclass
import logging

from omnimesh.cache import LocalNodeCache, MessageCache
from omnimesh.messaging.omnimesh import AccessLayerBackboneMessage, AccessLayerMessage, BackboneMessage, MessageClassification
from omnimesh.nodes.node import AccessNode, BackboneNode

class OmnimeshBridge:
    def __init__(self, bridge_id: int):
        self.bridge_id = bridge_id
        self._message_cache = MessageCache()
        self._local_node_cache = LocalNodeCache()
        self._logger = logging.getLogger(__name__)
        self._access_nodes: list[AccessNode] = []
        self._backbone_nodes: list[BackboneNode] = []

    async def on_local_access_layer_message(self, message: AccessLayerMessage) -> None:
        """Handle incoming message from local access layer
        
        Args:
            message (AccessLayerMessage): The incoming access layer message
        
        Returns:
            None
        """
        cached_message = self._message_cache.check(self.bridge_id, message)
        if cached_message is None:
            # Process the new message
            self._logger.debug(f"New message recieved from local mesh")
            if message.classification == MessageClassification.LOCAL_ONLY:
                self._logger.debug(f"Ignoring LOCAL_ONLY message [{message.message_id}]")
            else:
                await self.send_ALBM_to_backbone(message)
        else:
            # Duplicate message detected
            self._logger.debug(f"Ignoring duplicate message seen by {cached_message['source_bridge']}")

    async def send_ALBM_to_backbone(self, message: AccessLayerMessage) -> None:
        """Send Access Layer Message to backbone nodes
        
        Args:
            message (AccessLayerMessage): The access layer message to send
        
        Returns:
            None
        """
        for backbone_node in self._backbone_nodes:
            self._logger.debug(f"Sending ALBM to backbone node: {backbone_node}")
            backbone_message = AccessLayerBackboneMessage.from_access_layer_message(message, self.bridge_id)
            if message.classification == MessageClassification.BACKBONE_ELIGIBLE:
                pass
            else:
                await backbone_node.send_backbone_message(backbone_message, 0)  # 0 is broadcast

    async def on_backbone_message(self, message: BackboneMessage) -> None:
        """Handle incoming message from backbone
        
        Args:
            message (BackboneMessage): The incoming backbone message
        
        Returns:
            None
        """
        self._logger.debug(f"Backbone message received: {message}")
        # Implement backbone message handling logic here
    
    def add_access_node(self, node: AccessNode) -> None:
        self._access_nodes.append(node)
        node.set_message_handler(self.on_local_access_layer_message)
        self._logger.debug(f"Access node added: {node}")

    def add_backbone_node(self, node: BackboneNode) -> None:
        self._backbone_nodes.append(node)
        node.set_message_handler(self.on_backbone_message)
        self._logger.debug(f"Backbone node added: {node}")

    async def start(self) -> None:
        for node in self._access_nodes + self._backbone_nodes:
            await node.start()
        self._logger.info("OmnimeshBridge started")

    async def stop(self) -> None:
        for node in self._access_nodes + self._backbone_nodes:
            await node.stop()
        self._logger.info("OmnimeshBridge stopped")