import asyncio
import time
from typing import Any

from pubsub import pub
import meshtastic
import meshtastic.serial_interface
import meshtastic.tcp_interface

# Type alias for Meshtastic interface types
MeshtasticInterface = meshtastic.serial_interface.SerialInterface | meshtastic.tcp_interface.TCPInterface

from omnimesh.config.config import ConfigParser, FieldSpec, NodeConfigParser, ValidationError
from omnimesh.nodes.meshtastic.message import (
    MeshtasticAccessLayerMessage,
    MESHTASTIC_BROADCAST_ADDR,
    MESHTASTIC_BROADCAST_STR,
)
from omnimesh.messaging.omnimesh import AccessLayerMessage
from omnimesh.nodes.node import AccessNode


class MeshtasticConfigParser(NodeConfigParser):
    """Configuration parser for Meshtastic nodes."""

    _required_fields = {
        "connect_method": FieldSpec(
            field_type=str,
            description="Connection method: 'serial' or 'tcp'",
            example="serial",
        ),
        "address": FieldSpec(
            field_type=str,
            description="Device path for serial (e.g., '/dev/ttyUSB0') or IP for TCP (e.g., '192.168.1.100')",
            example="/dev/ttyUSB0",
        ),
    }

    def __repr__(self) -> str:
        method = self._config.get("connect_method", "unset")
        address = self._config.get("address", "unset")
        return f"MeshtasticConfigParser(connect_method={method!r}, address={address!r})"

    def custom_validation(self) -> list[ValidationError]:
        """Validate Meshtastic-specific configuration."""
        errors = []
        connect_method = self._config.get("connect_method")
        if connect_method not in ("serial", "tcp"):
            errors.append(
                ValidationError(
                    f"connect_method must be 'serial' or 'tcp', got '{connect_method}'"
                )
            )
        return errors

    def create_node(self) -> "MeshtasticAccessNode":
        """Create a MeshtasticAccessNode from the parsed configuration."""
        return MeshtasticAccessNode(
            connect_method=self._config["connect_method"],
            address=self._config["address"],
        )


class MeshtasticAccessNode(AccessNode):
    """Meshtastic Access Layer Node implementation.

    This node connects to a Meshtastic device via serial or TCP and bridges
    eligible messages between the local mesh and the OmniMesh backbone.
    Message eligibility is determined by the message classification.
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

    def __repr__(self) -> str:
        return (
            f"MeshtasticAccessNode(connect_method={self._connect_method!r}, "
            f"address={self._address!r}, running={self._running})"
        )

    def initialize(self) -> None:
        """Initialize node state."""
        self._interface: MeshtasticInterface | None = None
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

    async def _on_meshtastic_receive_async(self, packet: dict[str, Any]) -> None:
        """Async handler for incoming meshtastic packet.

        This method processes decoded packets and forwards them to the bridge.
        Message classification determines which packets are eligible for bridging.

        Args:
            packet: The received meshtastic packet dictionary
        """
        try:
            # Only process decoded packets
            if "decoded" not in packet:
                return

            decoded = packet["decoded"]

            # Extract packet fields - validate that source ID exists
            from_id = packet.get("fromId")
            if from_id is None:
                from_id = packet.get("from")

            if from_id is None:
                self._logger.warning(
                    f"Dropping meshtastic packet without 'fromId' or 'from': {packet}"
                )
                return

            to_id = packet.get("toId", packet.get("to", MESHTASTIC_BROADCAST_STR))

            # Convert string IDs to integers if needed (meshtastic uses hex strings like "!abcd1234")
            if isinstance(from_id, str):
                try:
                    cleaned_from_id = from_id.lstrip("!") if from_id.startswith("!") else from_id
                    from_id = int(cleaned_from_id, 16)
                except ValueError:
                    self._logger.warning(f"Invalid fromId format in packet: {from_id!r}; dropping packet")
                    return

            if isinstance(to_id, str):
                if to_id == MESHTASTIC_BROADCAST_STR:
                    to_id = MESHTASTIC_BROADCAST_ADDR
                else:
                    try:
                        cleaned_to_id = to_id.lstrip("!") if to_id.startswith("!") else to_id
                        to_id = int(cleaned_to_id, 16)
                    except ValueError:
                        self._logger.warning(f"Invalid toId format in packet: {to_id!r}; dropping packet")
                        return

            # Get the payload
            payload = decoded.get("payload", b"")
            if isinstance(payload, str):
                payload = payload.encode("utf-8")

            # Use the meshtastic packet's unique ID directly for deduplication
            packet_id = packet.get("id")
            if packet_id is None:
                self._logger.warning("Packet missing 'id' field, dropping packet")
                return

            # Update local node cache with the source node
            # NOTE: _local_node_cache is accessed from both this meshtastic receive thread
            # and the async event loop thread (via the bridge, e.g. is_local()). Its
            # implementation must therefore be safe for concurrent use.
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
                await self._message_handler(message)

        except Exception as e:
            self._logger.error(f"Error processing meshtastic packet: {e}", exc_info=True)

    def _on_meshtastic_receive(self, packet: dict[str, Any], interface: Any) -> None:
        """Handle incoming meshtastic packet from pubsub.

        This method is called synchronously by the meshtastic library's pubsub.
        It schedules the async handler on the event loop.

        Args:
            packet: The received meshtastic packet dictionary
            interface: The meshtastic interface that received the packet
        """
        if self._event_loop is not None:
            future = asyncio.run_coroutine_threadsafe(
                self._on_meshtastic_receive_async(packet),
                self._event_loop
            )

            def _log_future_exception(fut) -> None:
                try:
                    exc = fut.exception()
                    if exc is not None:
                        self._logger.error(
                            "Unhandled exception in _on_meshtastic_receive_async",
                            exc_info=exc,
                        )
                except Exception as callback_exc:
                    self._logger.error(
                        "Error while checking future from _on_meshtastic_receive_async: %s",
                        callback_exc,
                        exc_info=True,
                    )

            future.add_done_callback(_log_future_exception)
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
            if isinstance(message.message, bytes):
                try:
                    text = message.message.decode("utf-8")
                except UnicodeDecodeError as ude:
                    self._logger.error(
                        f"Failed to decode message payload as UTF-8: {ude}",
                        exc_info=True,
                    )
                    return
            else:
                text = str(message.message)

            # Determine destination
            if message.dest_id == MESHTASTIC_BROADCAST_ADDR:
                # Broadcast message - use ^all
                self._interface.sendText(text)
            else:
                # Validate that dest_id is a 32-bit unsigned integer
                if not isinstance(message.dest_id, int) or not (0 <= message.dest_id <= 0xFFFFFFFF):
                    self._logger.error(
                        f"Cannot send message: invalid dest_id '{message.dest_id}' "
                        f"(must be 32-bit unsigned integer)"
                    )
                    return
                # Direct message to specific node
                # Convert node ID to hex string format meshtastic expects
                dest_id_str = f"!{message.dest_id:08x}"
                self._interface.sendText(text, destinationId=dest_id_str)

            self._logger.debug(f"Message sent to mesh: dest={message.dest_id}")

        except Exception as e:
            self._logger.error(f"Error sending message to mesh: {e}", exc_info=True)


ConfigParser.register_access_node_type("meshtastic", MeshtasticConfigParser)
