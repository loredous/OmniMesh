import asyncio
import time
from typing import Any

from pubsub import pub
import meshtastic
import meshtastic.serial_interface
import meshtastic.tcp_interface

from omnimesh.config.config import ConfigParser, NodeConfigParser
from omnimesh.nodes.meshtastic.message import MeshtasticAccessLayerMessage
from omnimesh.messaging.omnimesh import AccessLayerMessage
from omnimesh.nodes.node import AccessNode


# Meshtastic broadcast address
MESHTASTIC_BROADCAST_ADDR = 0xFFFFFFFF


class MeshtasticConfigParser(NodeConfigParser):
    """Configuration parser for Meshtastic nodes"""
    _required_fields = {
        "connect_method": str,
        "address": str
    }


class MeshtasticAccessNode(AccessNode):
    """Meshtastic Access Layer Node implementation.

    This node connects to a Meshtastic device via serial or TCP and bridges
    TEXT_MESSAGE_APP messages between the local mesh and the OmniMesh backbone.
    """

    def __init__(self, connect_method: str = "serial", address: str | None = None):
        """Initialize a MeshtasticAccessNode.

        Args:
            connect_method: Connection method - "serial" or "tcp"
            address: Device path for serial (e.g., "/dev/ttyUSB0") or
                     IP address for TCP (e.g., "192.168.1.100").
                     If None for serial, auto-detection is attempted.
        """
        self._connect_method = connect_method
        self._address = address
        super().__init__()

    def initialize(self) -> None:
        """Initialize node state."""
        self._interface: meshtastic.serial_interface.SerialInterface | meshtastic.tcp_interface.TCPInterface | None = None
        self._logger.info(f"MeshtasticAccessNode initialized (method={self._connect_method}, address={self._address})")

    async def _on_start(self) -> None:
        """Start the Meshtastic interface and subscribe to messages."""
        self._logger.info("Starting MeshtasticAccessNode...")

        # Create the appropriate interface
        if self._connect_method == "tcp":
            self._interface = meshtastic.tcp_interface.TCPInterface(hostname=self._address)
        else:  # Default to serial
            self._interface = meshtastic.serial_interface.SerialInterface(devPath=self._address)

        # Subscribe to meshtastic messages
        pub.subscribe(self._on_meshtastic_receive, "meshtastic.receive")
        pub.subscribe(self._on_meshtastic_connection, "meshtastic.connection.established")
        pub.subscribe(self._on_meshtastic_connection_lost, "meshtastic.connection.lost")

        self._logger.info("MeshtasticAccessNode started")

    async def _on_stop(self) -> None:
        """Stop the Meshtastic interface and unsubscribe from messages."""
        self._logger.info("Stopping MeshtasticAccessNode...")

        # Unsubscribe from meshtastic messages
        pub.unsubscribe(self._on_meshtastic_receive, "meshtastic.receive")
        pub.unsubscribe(self._on_meshtastic_connection, "meshtastic.connection.established")
        pub.unsubscribe(self._on_meshtastic_connection_lost, "meshtastic.connection.lost")

        # Close the interface
        if self._interface is not None:
            self._interface.close()
            self._interface = None

        self._logger.info("MeshtasticAccessNode stopped")

    def _on_meshtastic_connection(self, interface: Any, topic: Any = None) -> None:
        """Handle meshtastic connection established event."""
        self._logger.info("Meshtastic connection established")

    def _on_meshtastic_connection_lost(self, interface: Any, topic: Any = None) -> None:
        """Handle meshtastic connection lost event."""
        self._logger.warning("Meshtastic connection lost")

    def _on_meshtastic_receive(self, packet: dict[str, Any], interface: Any) -> None:
        """Handle incoming meshtastic packet.

        This method is called synchronously by the meshtastic library's pubsub.
        We filter for TEXT_MESSAGE_APP messages and forward them to the bridge.

        Args:
            packet: The received meshtastic packet dictionary
            interface: The meshtastic interface that received the packet
        """
        try:
            # Only process decoded packets with TEXT_MESSAGE_APP portnum
            if "decoded" not in packet:
                return

            decoded = packet["decoded"]
            if decoded.get("portnum") != "TEXT_MESSAGE_APP":
                return

            # Extract packet fields
            from_id = packet.get("fromId", packet.get("from", 0))
            to_id = packet.get("toId", packet.get("to", MESHTASTIC_BROADCAST_ADDR))

            # Convert string IDs to integers if needed (meshtastic uses hex strings like "!abcd1234")
            if isinstance(from_id, str):
                from_id = int(from_id.lstrip("!"), 16) if from_id.startswith("!") else int(from_id, 16)
            if isinstance(to_id, str):
                if to_id == "^all":
                    to_id = MESHTASTIC_BROADCAST_ADDR
                else:
                    to_id = int(to_id.lstrip("!"), 16) if to_id.startswith("!") else int(to_id, 16)

            # Get the payload
            payload = decoded.get("payload", b"")
            if isinstance(payload, str):
                payload = payload.encode("utf-8")

            # Generate a unique message ID from packet ID or hash
            packet_id = packet.get("id", hash((from_id, to_id, payload, time.time())))

            # Update local node cache with the source node
            if self._local_node_cache is not None:
                self._local_node_cache.check(from_id)

            # Create the access layer message
            message = MeshtasticAccessLayerMessage(
                message_id=packet_id,
                source_id=from_id,
                dest_id=to_id,
                rx_timestamp=int(time.time()),
                message=payload,
                portnum=decoded.get("portnum", "UNKNOWN")
            )

            self._logger.debug(f"Received meshtastic message: {message}")

            # Forward to bridge via message handler
            if self._message_handler is not None:
                # Schedule the async handler on the event loop
                if self._event_loop is not None:
                    asyncio.run_coroutine_threadsafe(
                        self._message_handler(message),
                        self._event_loop
                    )

        except Exception as e:
            self._logger.error(f"Error processing meshtastic packet: {e}", exc_info=True)

    async def send_access_layer_message(self, message: AccessLayerMessage) -> None:
        """Send Access Layer Message to the mesh network.

        Args:
            message: The message to send

        Returns:
            None
        """
        if self._interface is None:
            self._logger.error("Cannot send message: interface not connected")
            return

        self._logger.debug(f"Sending ALM to mesh network: {message}")

        try:
            # Decode message payload to text
            text = message.message.decode("utf-8") if isinstance(message.message, bytes) else str(message.message)

            # Determine destination
            if message.dest_id == MESHTASTIC_BROADCAST_ADDR:
                # Broadcast message
                self._interface.sendText(text)
            else:
                # Direct message to specific node
                # Convert node ID to hex string format meshtastic expects
                dest_id_str = f"!{message.dest_id:08x}"
                self._interface.sendText(text, destinationId=dest_id_str)

            self._logger.debug(f"Message sent to mesh: dest={message.dest_id}")

        except Exception as e:
            self._logger.error(f"Error sending message to mesh: {e}", exc_info=True)


ConfigParser.register_access_node_type("meshtastic", MeshtasticConfigParser)