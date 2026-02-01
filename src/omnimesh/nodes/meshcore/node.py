"""Meshcore Backbone Node implementation for OmniMesh.

This module provides a backbone node that uses the Meshcore mesh network
to communicate between OmniMesh bridge nodes.
"""

import base64
import time

from meshcore import MeshCore
from meshcore.events import Event, EventType

from omnimesh.config.config import ConfigParser, FieldSpec, NodeConfigParser, ValidationError
from omnimesh.messaging.omnimesh import BackboneMessage
from omnimesh.nodes.node import BackboneNode


# Broadcast destination (send to all known contacts)
MESHCORE_BROADCAST_DEST = 0


class MeshcoreConfigParser(NodeConfigParser):
    """Configuration parser for Meshcore backbone nodes."""

    _required_fields = {
        "connect_method": FieldSpec(
            field_type=str,
            description="Connection method: 'serial', 'tcp', or 'ble'",
            example="serial",
        ),
        "address": FieldSpec(
            field_type=str,
            description="Device path for serial, 'host:port' for TCP, or MAC address for BLE",
            example="/dev/ttyUSB1",
        ),
    }
    _optional_fields = {
        "ble_pin": FieldSpec(
            field_type=str,
            description="PIN for BLE pairing (only used with ble connect_method)",
            default=None,
            example="123456",
        ),
        "channel": FieldSpec(
            field_type=int,
            description="Channel number for broadcast messages (0-255)",
            default=0,
            example=0,
        ),
    }

    def __repr__(self) -> str:
        method = self._config.get("connect_method", "unset")
        address = self._config.get("address", "unset")
        channel = self._config.get("channel", 0)
        return (
            f"MeshcoreConfigParser(connect_method={method!r}, "
            f"address={address!r}, channel={channel})"
        )

    def custom_validation(self) -> list[ValidationError]:
        """Validate Meshcore-specific configuration."""
        errors = []
        connect_method = self._config.get("connect_method")
        if connect_method not in ("serial", "tcp", "ble"):
            errors.append(
                ValidationError(
                    f"connect_method must be 'serial', 'tcp', or 'ble', got '{connect_method}'"
                )
            )
        return errors

    def create_node(self) -> "MeshcoreBackboneNode":
        """Create a MeshcoreBackboneNode from the parsed configuration."""
        return MeshcoreBackboneNode(
            connect_method=self._config["connect_method"],
            address=self._config["address"],
            ble_pin=self._config.get("ble_pin"),
            channel=self._config.get("channel", 0),
        )


class MeshcoreBackboneNode(BackboneNode):
    """Meshcore Backbone Node implementation.

    This node connects to a Meshcore device via serial, TCP, or BLE and
    enables communication between OmniMesh bridge nodes over the Meshcore
    mesh network.

    Attributes:
        _connect_method: Connection method - "serial", "tcp", or "ble"
        _address: Device path for serial, IP:port for TCP, or MAC for BLE
    """

    def __init__(
        self,
        connect_method: str = "serial",
        address: str | None = None,
        ble_pin: str | None = None,
        channel: int = 0,
    ):
        """Initialize a MeshcoreBackboneNode.

        Args:
            connect_method: Connection method - "serial", "tcp", or "ble"
            address: Device path for serial (e.g., "/dev/ttyUSB0"),
                     IP:port for TCP (e.g., "192.168.1.100:4403"),
                     or MAC address for BLE (e.g., "AA:BB:CC:DD:EE:FF").
            ble_pin: Optional PIN for BLE pairing.
            channel: Channel number for broadcast messages (0-255, default: 0).
        """
        self._connect_method = connect_method
        self._address = address
        self._ble_pin = ble_pin
        self._channel = channel
        super().__init__()

    def __repr__(self) -> str:
        return (
            f"MeshcoreBackboneNode(connect_method={self._connect_method!r}, "
            f"address={self._address!r}, channel={self._channel}, "
            f"running={self._running})"
        )

    def initialize(self) -> None:
        """Initialize node state."""
        self._meshcore: MeshCore | None = None
        self._subscriptions: list = []
        self._bridge_id_to_pubkey: dict[int, str] = {}
        self._pubkey_to_bridge_id: dict[str, int] = {}
        self._logger.info(
            f"MeshcoreBackboneNode initialized "
            f"(method={self._connect_method}, address={self._address})"
        )

    async def _on_start(self) -> None:
        """Start the Meshcore interface and subscribe to messages."""
        self._logger.info("Starting MeshcoreBackboneNode...")

        # Validate address is set
        if self._address is None:
            raise ValueError(
                f"Address must be set for connection method '{self._connect_method}'"
            )

        # Validate connection method
        if self._connect_method not in ("serial", "tcp", "ble"):
            raise ValueError(
                f"Unknown connection method '{self._connect_method}'. "
                f"Must be 'serial', 'tcp', or 'ble'"
            )

        # Create the appropriate interface based on connection method
        if self._connect_method == "tcp":
            host, port = self._parse_tcp_address(self._address)
            self._meshcore = await MeshCore.create_tcp(
                host=host,
                port=port,
                auto_reconnect=True,
                max_reconnect_attempts=5,
            )
        elif self._connect_method == "ble":
            self._meshcore = await MeshCore.create_ble(
                address=self._address,
                pin=self._ble_pin,
                auto_reconnect=True,
                max_reconnect_attempts=5,
            )
        else:  # Default to serial
            self._meshcore = await MeshCore.create_serial(
                port=self._address,
                baudrate=115200,
                auto_reconnect=True,
                max_reconnect_attempts=5,
            )

        await self._meshcore.ensure_contacts()

        # Subscribe to message events
        contact_sub = self._meshcore.subscribe(
            EventType.CONTACT_MSG_RECV,
            self._on_meshcore_contact_message,
        )
        self._subscriptions.append(contact_sub)

        channel_sub = self._meshcore.subscribe(
            EventType.CHANNEL_MSG_RECV,
            self._on_meshcore_channel_message,
        )
        self._subscriptions.append(channel_sub)

        # Subscribe to connection state changes
        connected_sub = self._meshcore.subscribe(
            EventType.CONNECTED,
            self._on_meshcore_connected,
        )
        self._subscriptions.append(connected_sub)

        disconnected_sub = self._meshcore.subscribe(
            EventType.DISCONNECTED,
            self._on_meshcore_disconnected,
        )
        self._subscriptions.append(disconnected_sub)

        # Start auto-fetching messages from the device
        await self._meshcore.start_auto_message_fetching()

        self._logger.info("MeshcoreBackboneNode started")

    async def _on_stop(self) -> None:
        """Stop the Meshcore interface and unsubscribe from messages."""
        self._logger.info("Stopping MeshcoreBackboneNode...")

        if self._meshcore:
            # Stop auto-fetching messages
            await self._meshcore.stop_auto_message_fetching()

            # Unsubscribe from all events
            for sub in self._subscriptions:
                self._meshcore.unsubscribe(sub)
            self._subscriptions.clear()

            # Disconnect from the device
            await self._meshcore.disconnect()
            self._meshcore = None

        self._logger.info("MeshcoreBackboneNode stopped")

    async def _on_meshcore_connected(self, event: Event) -> None:
        """Handle Meshcore connection established event."""
        self._logger.info("Meshcore connection established")

    async def _on_meshcore_disconnected(self, event: Event) -> None:
        """Handle Meshcore connection lost event."""
        self._logger.warning("Meshcore connection lost")

    async def _on_meshcore_contact_message(self, event: Event) -> None:
        """Handle incoming direct message from a Meshcore contact.

        Args:
            event: The Meshcore event containing the message
        """
        await self._process_meshcore_message(event)

    async def _on_meshcore_channel_message(self, event: Event) -> None:
        """Handle incoming channel/broadcast message from Meshcore.

        Args:
            event: The Meshcore event containing the message
        """
        await self._process_meshcore_message(event)

    async def _process_meshcore_message(self, event: Event) -> None:
        """Process an incoming Meshcore message.

        Args:
            event: The Meshcore event containing the message
        """
        try:
            payload = event.payload
            if not payload:
                self._logger.warning("Received empty Meshcore message")
                return

            
            # Get the message content
            msg_content = payload.get("text", "")
            if not msg_content:
                self._logger.debug("Received Meshcore message with no content")
                return

            msg_from, msg_text = msg_content.split(":", 1)
            # Get sender's public key for bridge ID lookup
            from_pubkey = payload.get("from", "")

            # Try to decode the message as a BackboneMessage
            try:
                # Messages are base64 encoded for transport
                message_bytes = base64.b64decode(msg_text.strip())
                backbone_message = BackboneMessage.parse(message_bytes)
            except Exception as e:
                self._logger.debug(
                    f"Received non-OmniMesh message from {from_pubkey[:16]}...: {e}"
                )
                return

            self._logger.debug(
                f"Received backbone message from {from_pubkey[:16]}...: {backbone_message}"
            )

            # Update bridge ID mapping if we can extract it from the message
            self._update_bridge_mapping_from_message(backbone_message, from_pubkey)

            # Forward to the bridge's message handler
            if self._message_handler is not None:
                await self._message_handler(backbone_message)

        except Exception as e:
            self._logger.error(
                f"Error processing Meshcore message: {e}", exc_info=True
            )

    def _update_bridge_mapping_from_message(
        self, message: BackboneMessage, pubkey: str
    ) -> None:
        """Update the bridge ID to public key mapping from received messages.

        Args:
            message: The received BackboneMessage
            pubkey: The sender's public key
        """
        # Guard against missing or empty pubkeys
        if pubkey is None or pubkey == "":
            self._logger.debug("Skipping bridge mapping for missing or empty pubkey")
            return

        # Extract bridge ID from message if available
        bridge_id = None

        if hasattr(message, "_bridge_id"):
            bridge_id = message._bridge_id
        elif hasattr(message, "_source_bridge_id"):
            bridge_id = message._source_bridge_id

        if bridge_id is not None and bridge_id != 0:
            if pubkey not in self._pubkey_to_bridge_id:
                self._logger.info(
                    f"Learned bridge {bridge_id} at pubkey {pubkey[:16]}..."
                )
            self._bridge_id_to_pubkey[bridge_id] = pubkey
            self._pubkey_to_bridge_id[pubkey] = bridge_id

    async def send_backbone_message(
        self, message: BackboneMessage, destination_node: int
    ) -> None:
        """Send a BackboneMessage to a remote backbone node.

        Args:
            message: The BackboneMessage to send
            destination_node: The destination bridge ID, or 0 for broadcast
        """
        if self._meshcore is None or not self._meshcore.is_connected:
            self._logger.error("Cannot send message: not connected to Meshcore device")
            return

        try:
            # Serialize and encode the message
            serialized = message.serialize()
            encoded = base64.b64encode(serialized).decode("ascii")

            if destination_node == MESHCORE_BROADCAST_DEST:
                # Broadcast to all known contacts
                await self._broadcast_to_all_contacts(encoded)
            else:
                # Send to specific bridge
                await self._send_to_bridge(destination_node, encoded)

        except Exception as e:
            self._logger.error(
                f"Error sending backbone message: {e}", exc_info=True
            )

    async def _broadcast_to_all_contacts(self, encoded_message: str) -> None:
        """Broadcast a message to the configured Meshcore channel.

        Args:
            encoded_message: The base64-encoded message to send
        """
        try:
            result = await self._meshcore.commands.send_chan_msg(
                chan=self._channel,
                msg=encoded_message
            )

            if result.type == EventType.ERROR:
                self._logger.error(
                    f"Failed to broadcast to channel '{self._channel}': {result.payload}"
                )
            else:
                self._logger.debug(
                    f"Broadcast sent to channel '{self._channel}'"
                )

        except Exception as e:
            self._logger.error(
                f"Error broadcasting to channel '{self._channel}': {e}",
                exc_info=True,
            )

    async def _send_to_bridge(self, bridge_id: int, encoded_message: str) -> None:
        """Send a message to a specific bridge.

        Args:
            bridge_id: The destination bridge ID
            encoded_message: The base64-encoded message to send
        """
        # Look up the public key for this bridge ID
        pubkey = self._bridge_id_to_pubkey.get(bridge_id)

        if pubkey is None:
            self._logger.warning(
                f"Unknown bridge ID {bridge_id}, broadcasting instead"
            )
            await self._broadcast_to_all_contacts(encoded_message)
            return

        try:
            result = await self._meshcore.commands.send_msg(
                dst=pubkey,
                msg=encoded_message,
                timestamp=int(time.time()),
            )

            if result.type == EventType.ERROR:
                self._logger.error(
                    f"Failed to send to bridge {bridge_id}: {result.payload}"
                )
            else:
                self._logger.debug(f"Message sent to bridge {bridge_id}")

        except Exception as e:
            self._logger.error(
                f"Error sending to bridge {bridge_id}: {e}", exc_info=True
            )

    def register_bridge(self, bridge_id: int, pubkey: str) -> None:
        """Manually register a bridge ID to public key mapping.

        This can be used to pre-configure known bridges before they're
        discovered through message exchange.

        Args:
            bridge_id: The bridge's numeric ID
            pubkey: The bridge's Meshcore public key
        """
        self._bridge_id_to_pubkey[bridge_id] = pubkey
        self._pubkey_to_bridge_id[pubkey] = bridge_id
        self._logger.info(f"Registered bridge {bridge_id} at pubkey {pubkey[:16]}...")

    def get_known_bridges(self) -> dict[int, str]:
        """Get all known bridge ID to public key mappings.

        Returns:
            Dictionary mapping bridge IDs to public keys
        """
        return dict(self._bridge_id_to_pubkey)

    def _parse_tcp_address(self, address: str) -> tuple[str, int]:
        """Parse a TCP address string into host and port.
        
        Supports both IPv4 (host:port) and IPv6 ([host]:port) formats.

        Args:
            address: Address in "host:port" or "[host]:port" format

        Returns:
            Tuple of (host, port)

        Raises:
            ValueError: If address format is invalid
        """
        # Handle IPv6 bracketed format: [host]:port
        if address.startswith("["):
            bracket_end = address.find("]")
            if bracket_end == -1:
                raise ValueError(
                    f"Invalid IPv6 address format: {address}. Expected '[host]:port'"
                )
            host = address[1:bracket_end]
            port_part = address[bracket_end + 1:]
            if not port_part.startswith(":"):
                raise ValueError(
                    f"Invalid IPv6 address format: {address}. Expected '[host]:port'"
                )
            try:
                port = int(port_part[1:])
            except ValueError:
                raise ValueError(f"Invalid port number in address: {address}")
            return host, port
        
        # Handle IPv4 format: host:port
        # Ensure there's exactly one colon (to reject ambiguous IPv6 without brackets)
        if ":" not in address:
            raise ValueError(
                f"Invalid TCP address format: {address}. Expected 'host:port' or '[host]:port'"
            )
        if address.count(":") > 1:
            raise ValueError(
                f"Ambiguous address format: {address}. IPv6 addresses must use bracket notation '[host]:port'"
            )
        parts = address.rsplit(":", 1)
        host = parts[0]
        try:
            port = int(parts[1])
        except ValueError:
            raise ValueError(f"Invalid port number in address: {address}")
        return host, port


# Register with the configuration system
ConfigParser.register_backbone_node_type("meshcore", MeshcoreConfigParser)
