import logging

from omnimesh.cache import LocalNodeCache, MessageCache
from omnimesh.messaging.omnimesh import AccessLayerBackboneMessage, AccessLayerMessage, BackboneMessage, BackboneMessageType, MessageClassification
from omnimesh.nodes.node import AccessNode, BackboneNode


class OmnimeshBridge:
    """Core orchestrator for OmniMesh message bridging.

    Manages message flow between access layer nodes (local mesh) and
    backbone nodes (inter-bridge network).
    """

    def __init__(self, bridge_id: int):
        """Initialize the bridge.

        Args:
            bridge_id: Unique identifier for this bridge
        """
        self.bridge_id = bridge_id
        self._message_cache = MessageCache()
        self._local_node_cache = LocalNodeCache()
        self._logger = logging.getLogger(__name__)
        self._access_nodes: list[AccessNode] = []
        self._backbone_nodes: list[BackboneNode] = []
        self._logger.debug(f"OmnimeshBridge initialized: {self!r}")

    def __repr__(self) -> str:
        return (
            f"OmnimeshBridge(bridge_id={self.bridge_id}, "
            f"access_nodes={len(self._access_nodes)}, "
            f"backbone_nodes={len(self._backbone_nodes)})"
        )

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
            self._logger.debug(f"New message received from local mesh")
            if message.classification == MessageClassification.LOCAL_ONLY:
                self._logger.debug(f"Ignoring LOCAL_ONLY message [{message.message_id}]")
            elif self._should_forward_to_backbone(message):
                await self.send_ALBM_to_backbone(message)
            else:
                self._logger.debug(f"Message [{message.message_id}] not forwarded - destination is local")
        else:
            # Duplicate message detected
            self._logger.debug(f"Ignoring duplicate message seen by {cached_message['source_bridge']}")

    def _should_forward_to_backbone(self, message: AccessLayerMessage) -> bool:
        """Determine if a message should be forwarded to the backbone.

        Uses message classification to determine forwarding:
        - BROADCAST: Always forwarded (if not duplicate)
        - BACKBONE_ELIGIBLE: Only forwarded if destination is NOT in local node cache
        - LOCAL_ONLY: Never forwarded (handled earlier in on_local_access_layer_message)

        Args:
            message: The access layer message to evaluate

        Returns:
            True if the message should be forwarded, False otherwise
        """
        # Use message classification to determine if broadcast
        if message.classification == MessageClassification.BROADCAST:
            return True

        # For BACKBONE_ELIGIBLE messages, only forward if destination is NOT local
        if self._local_node_cache.is_local(message.dest_id):
            self._logger.debug(f"Destination {message.dest_id} is local, not forwarding to backbone")
            return False

        return True

    async def send_ALBM_to_backbone(self, message: AccessLayerMessage) -> None:
        """Send Access Layer Message to backbone nodes

        Args:
            message (AccessLayerMessage): The access layer message to send

        Returns:
            None
        """
        backbone_message = AccessLayerBackboneMessage.from_access_layer_message(message, self.bridge_id)
        for backbone_node in self._backbone_nodes:
            self._logger.debug(f"Sending ALBM to backbone node: {backbone_node}")
            await backbone_node.send_backbone_message(backbone_message, 0)  # 0 is broadcast

    async def on_backbone_message(self, message: BackboneMessage) -> None:
        """Handle incoming message from backbone

        Args:
            message (BackboneMessage): The incoming backbone message

        Returns:
            None
        """
        self._logger.debug(f"Backbone message received: {message}")

        if message._message_type == BackboneMessageType.ACCESS_LAYER_MESSAGE:
            await self._handle_access_layer_backbone_message(message)
        else:
            self._logger.debug(f"Unhandled backbone message type: {message._message_type}")

    async def _handle_access_layer_backbone_message(self, message: AccessLayerBackboneMessage) -> None:
        """Handle an AccessLayerBackboneMessage received from the backbone.

        This method checks for duplicates and forwards the message to local access nodes
        if it hasn't been seen before.

        Args:
            message: The AccessLayerBackboneMessage to handle
        """
        # Generate a deterministic message ID for cache checking
        # Combine source bridge ID, timestamp, source node, dest node, and payload hash
        # to create a unique identifier that's consistent across nodes
        import hashlib
        payload_hash = hashlib.sha256(message._payload_data).hexdigest()[:16]
        msg_id_str = f"{message._source_bridge_id}:{message._timestamp}:{message._access_layer_source}:{message._access_layer_destination}:{payload_hash}"
        # Use SHA256 for deterministic hashing across different Python processes
        # Convert first 8 bytes of hash to int for a stable message ID
        robust_message_id = int.from_bytes(
            hashlib.sha256(msg_id_str.encode('utf-8')).digest()[:8],
            byteorder='big',
            signed=True
        )

        # Convert backbone message to AccessLayerMessage for cache check
        access_message = AccessLayerMessage(
            message_id=robust_message_id,
            source_id=message._access_layer_source,
            dest_id=message._access_layer_destination,
            rx_timestamp=message._timestamp,
            message=message._payload_data
        )

        cached = self._message_cache.check(message._source_bridge_id, access_message)
        if cached is not None:
            self._logger.debug(f"Ignoring duplicate backbone message from bridge {message._source_bridge_id}")
            return

        # Forward to all access nodes
        for access_node in self._access_nodes:
            self._logger.debug(f"Forwarding backbone message to access node: {access_node}")
            await access_node.send_access_layer_message(access_message)
    
    def add_access_node(self, node: AccessNode) -> None:
        self._access_nodes.append(node)
        node.set_message_handler(self.on_local_access_layer_message)
        node.set_local_node_cache(self._local_node_cache)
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