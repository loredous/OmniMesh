"""Console node implementations for interactive testing.

This module provides ConsoleAccessNode and ConsoleBackboneNode that allow
manual generation and inspection of mesh traffic via simple text commands.
"""

import asyncio
import logging
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from omnimesh.config.config import ConfigParser, FieldSpec, NodeConfigParser
from omnimesh.messaging.omnimesh import (
    AccessLayerMessage,
    AccessLayerBackboneMessage,
    BackboneMessage,
    BackboneMessageType,
    HeartbeatMessage,
    BROADCAST_ADDRESS,
)
from omnimesh.nodes.node import AccessNode, BackboneNode


class ConsoleConfigParser(NodeConfigParser):
    """Configuration parser for ConsoleAccessNode.

    Optional fields:
        node_id: Simulated node ID for outgoing messages (default: 0x12345678)
        prompt: Input prompt string (default: "> ")
    """

    _optional_fields = {
        "node_id": FieldSpec(
            int,
            "Simulated node ID for outgoing messages",
            default=0x12345678,
            example=0x12345678,
        ),
        "prompt": FieldSpec(
            str,
            "Input prompt string",
            default="> ",
            example="> ",
        ),
    }

    def create_node(self) -> "ConsoleAccessNode":
        """Create a ConsoleAccessNode from the parsed configuration.

        Returns:
            A configured ConsoleAccessNode instance
        """
        node_id = self.get_config_value("node_id", self._optional_fields["node_id"].default)
        prompt = self.get_config_value("prompt", self._optional_fields["prompt"].default)
        return ConsoleAccessNode(node_id=node_id, prompt=prompt)


class ConsoleAccessNode(AccessNode):
    """Access node that reads commands from stdin and prints messages to stdout.

    Commands:
        send <dest_id_hex> <message> - Send to specific destination
        broadcast <message> - Send broadcast message
        quit or exit - Stop the node

    Received messages are printed in format:
        [RX] id=123 src=0xabcd1234 dst=0xffffffff: Hello world
    """

    def __init__(self, node_id: int = 0x12345678, prompt: str = "> "):
        """Initialize the console access node.

        Args:
            node_id: Simulated node ID for outgoing messages
            prompt: Input prompt string displayed before reading input
        """
        self._node_id = node_id
        self._prompt = prompt
        super().__init__()

    def __repr__(self) -> str:
        return (
            f"ConsoleAccessNode(node_id={self._node_id:#x}, "
            f"running={self._running}, "
            f"has_handler={self._message_handler is not None})"
        )

    def initialize(self) -> None:
        """Initialize node state."""
        self._logger = logging.getLogger(__name__)
        self._input_task: asyncio.Task | None = None
        self._executor: ThreadPoolExecutor | None = None
        self._message_counter = 0
        self._logger.debug(f"ConsoleAccessNode initialized with node_id={self._node_id:#x}")

    async def _on_start(self) -> None:
        """Start the input reading loop."""
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="console-input")
        self._input_task = asyncio.create_task(self._input_loop())
        self._logger.info("Console input loop started")

    async def _on_stop(self) -> None:
        """Stop the input reading loop."""
        if self._input_task:
            self._input_task.cancel()
            try:
                await self._input_task
            except asyncio.CancelledError:
                # Cancellation is expected here when stopping the input loop.
                pass
            self._input_task = None

        if self._executor:
            self._executor.shutdown(wait=True)
            self._executor = None

        self._logger.info("Console input loop stopped")

    async def _input_loop(self) -> None:
        """Read and process commands from stdin."""
        loop = asyncio.get_event_loop()

        while self._running:
            try:
                # Read input asynchronously using executor
                line = await loop.run_in_executor(
                    self._executor,
                    self._read_line_sync
                )

                if line is None:
                    # EOF received
                    self._logger.info("EOF received, stopping")
                    # Ensure node no longer appears to be running after EOF
                    self._running = False
                    break

                await self._process_command(line.strip())

            except asyncio.CancelledError:
                break
            except Exception as e:
                self._logger.error(f"Error in input loop: {e}")

    def _read_line_sync(self) -> str | None:
        """Synchronously read a line from stdin with prompt.

        Returns:
            The line read, or None on EOF
        """
        try:
            sys.stdout.write(self._prompt)
            sys.stdout.flush()
            line = sys.stdin.readline()
            if not line:  # EOF
                return None
            return line
        except EOFError:
            return None

    async def _process_command(self, command: str) -> None:
        """Process a single command.

        Args:
            command: The command string to process
        """
        if not command:
            return

        parts = command.split(maxsplit=2)
        cmd = parts[0].lower()

        if cmd in ("quit", "exit"):
            self._logger.info("Quit command received")
            print("[INFO] Exiting...")
            # Signal to stop - the bridge should handle graceful shutdown
            self._running = False
            return

        if cmd == "broadcast":
            if len(parts) < 2:
                print("[ERROR] Usage: broadcast <message>")
                return
            message_text = parts[1] if len(parts) == 2 else parts[1] + " " + parts[2]
            await self._send_message(BROADCAST_ADDRESS, message_text)

        elif cmd == "send":
            if len(parts) < 3:
                print("[ERROR] Usage: send <dest_id_hex> <message>")
                return
            dest_str = parts[1]
            message_text = parts[2]
            try:
                dest_id = self._parse_hex_id(dest_str)
                await self._send_message(dest_id, message_text)
            except ValueError as e:
                print(f"[ERROR] Invalid destination ID: {e}")

        else:
            print(f"[ERROR] Unknown command: {cmd}")
            print("[HELP] Commands: send <dest_id_hex> <message>, broadcast <message>, quit/exit")

    def _parse_hex_id(self, hex_str: str) -> int:
        """Parse a hex ID string with or without 0x prefix.

        Args:
            hex_str: Hex string like "0xabcd1234" or "abcd1234"

        Returns:
            The parsed integer value

        Raises:
            ValueError: If the string is not a valid hex number
        """
        if hex_str.lower().startswith("0x"):
            hex_str = hex_str[2:]
        return int(hex_str, 16)

    def _generate_message_id(self) -> int:
        """Generate a unique message ID.

        Returns:
            A unique message ID based on timestamp and counter
        """
        self._message_counter += 1
        # Use lower 20 bits of timestamp + 12 bits of counter
        timestamp_part = int(time.time()) & 0xFFFFF
        counter_part = self._message_counter & 0xFFF
        return (timestamp_part << 12) | counter_part

    async def _send_message(self, dest_id: int, message_text: str) -> None:
        """Create and send an access layer message.

        Args:
            dest_id: Destination node ID
            message_text: Text content of the message
        """
        message = AccessLayerMessage(
            message_id=self._generate_message_id(),
            source_id=self._node_id,
            dest_id=dest_id,
            rx_timestamp=int(time.time()),
            message=message_text.encode("utf-8"),
        )

        dest_str = "broadcast" if dest_id == BROADCAST_ADDRESS else f"{dest_id:#010x}"
        print(f"[TX] Sent to {dest_str}: {message_text}")
        self._logger.debug(f"Sending message: {message}")

        if self._message_handler:
            await self._message_handler(message)
        else:
            self._logger.warning("No message handler set, message not forwarded")

    async def send_access_layer_message(self, message: AccessLayerMessage) -> None:
        """Print a received message to stdout.

        Args:
            message: The message received from the backbone
        """
        try:
            message_text = message.message.decode("utf-8")
        except UnicodeDecodeError:
            message_text = message.message.hex()

        print(
            f"[RX] id={message.message_id} "
            f"src={message.source_id:#010x} "
            f"dst={message.dest_id:#010x}: "
            f"{message_text}"
        )
        self._logger.debug(f"Received message: {message}")


# Broadcast destination for backbone messages
BACKBONE_BROADCAST_DEST = 0


class ConsoleBackboneConfigParser(NodeConfigParser):
    """Configuration parser for ConsoleBackboneNode.

    Optional fields:
        bridge_id: Simulated bridge ID for outgoing messages (default: 1)
        prompt: Input prompt string (default: "backbone> ")
    """

    _optional_fields = {
        "bridge_id": FieldSpec(
            int,
            "Simulated bridge ID for outgoing messages",
            default=1,
            example=1,
        ),
        "prompt": FieldSpec(
            str,
            "Input prompt string",
            default="backbone> ",
            example="backbone> ",
        ),
    }

    def create_node(self) -> "ConsoleBackboneNode":
        """Create a ConsoleBackboneNode from the parsed configuration.

        Returns:
            A configured ConsoleBackboneNode instance
        """
        bridge_id = self.get_config_value("bridge_id", self._optional_fields["bridge_id"].default)
        prompt = self.get_config_value("prompt", self._optional_fields["prompt"].default)
        return ConsoleBackboneNode(bridge_id=bridge_id, prompt=prompt)


class ConsoleBackboneNode(BackboneNode):
    """Backbone node that reads commands from stdin and prints messages to stdout.

    Commands:
        heartbeat - Send a heartbeat message (broadcast)
        send <bridge_id> <src_hex> <dst_hex> <message> - Send ALM to specific bridge
        broadcast <src_hex> <dst_hex> <message> - Broadcast ALM to all bridges
        quit or exit - Stop the node

    Received messages are printed in format:
        [RX] type=HEARTBEAT bridge_id=1 timestamp=1234567890
        [RX] type=ACCESS_LAYER_MESSAGE src=0xabcd1234 dst=0xffffffff: Hello
    """

    def __init__(self, bridge_id: int = 1, prompt: str = "backbone> "):
        """Initialize the console backbone node.

        Args:
            bridge_id: Simulated bridge ID for outgoing messages
            prompt: Input prompt string displayed before reading input
        """
        self._bridge_id = bridge_id
        self._prompt = prompt
        super().__init__()

    def __repr__(self) -> str:
        return (
            f"ConsoleBackboneNode(bridge_id={self._bridge_id}, "
            f"running={self._running}, "
            f"has_handler={self._message_handler is not None})"
        )

    def initialize(self) -> None:
        """Initialize node state."""
        self._logger = logging.getLogger(__name__)
        self._input_task: asyncio.Task | None = None
        self._executor: ThreadPoolExecutor | None = None
        self._logger.debug(f"ConsoleBackboneNode initialized with bridge_id={self._bridge_id}")

    async def _on_start(self) -> None:
        """Start the input reading loop."""
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="console-backbone-input")
        self._input_task = asyncio.create_task(self._input_loop())
        self._logger.info("Console backbone input loop started")

    async def _on_stop(self) -> None:
        """Stop the input reading loop."""
        if self._input_task:
            self._input_task.cancel()
            try:
                await self._input_task
            except asyncio.CancelledError:
                # Expected during normal shutdown when the input task is cancelled.
                pass
            self._input_task = None

        if self._executor:
            self._executor.shutdown(wait=True)
            self._executor = None

        self._logger.info("Console backbone input loop stopped")

    async def _input_loop(self) -> None:
        """Read and process commands from stdin."""
        loop = asyncio.get_event_loop()

        while self._running:
            try:
                # Read input asynchronously using executor
                line = await loop.run_in_executor(
                    self._executor,
                    self._read_line_sync
                )

                if line is None:
                    # EOF received
                    self._logger.info("EOF received, stopping")
                    # Ensure node no longer appears to be running after EOF
                    self._running = False
                    break

                await self._process_command(line.strip())

            except asyncio.CancelledError:
                break
            except Exception as e:
                self._logger.error(f"Error in input loop: {e}")

    def _read_line_sync(self) -> str | None:
        """Synchronously read a line from stdin with prompt.

        Returns:
            The line read, or None on EOF
        """
        try:
            sys.stdout.write(self._prompt)
            sys.stdout.flush()
            line = sys.stdin.readline()
            if not line:  # EOF
                return None
            return line
        except EOFError:
            return None

    async def _process_command(self, command: str) -> None:
        """Process a single command.

        Args:
            command: The command string to process
        """
        if not command:
            return

        parts = command.split(maxsplit=4)
        cmd = parts[0].lower()

        if cmd in ("quit", "exit"):
            self._logger.info("Quit command received")
            print("[INFO] Exiting...")
            self._running = False
            return

        if cmd == "heartbeat":
            await self._send_heartbeat()

        elif cmd == "broadcast":
            # broadcast <src_hex> <dst_hex> <message>
            if len(parts) < 4:
                print("[ERROR] Usage: broadcast <src_hex> <dst_hex> <message>")
                return
            try:
                src_id = self._parse_hex_id(parts[1])
                dst_id = self._parse_hex_id(parts[2])
                message_text = parts[3] if len(parts) == 4 else parts[3] + " " + parts[4]
                await self._send_alm(BACKBONE_BROADCAST_DEST, src_id, dst_id, message_text)
            except ValueError as e:
                print(f"[ERROR] Invalid ID: {e}")

        elif cmd == "send":
            # send <bridge_id> <src_hex> <dst_hex> <message>
            if len(parts) < 5:
                print("[ERROR] Usage: send <bridge_id> <src_hex> <dst_hex> <message>")
                return
            try:
                dest_bridge = int(parts[1])
                src_id = self._parse_hex_id(parts[2])
                dst_id = self._parse_hex_id(parts[3])
                message_text = parts[4]
                await self._send_alm(dest_bridge, src_id, dst_id, message_text)
            except ValueError as e:
                print(f"[ERROR] Invalid ID: {e}")

        else:
            print(f"[ERROR] Unknown command: {cmd}")
            print("[HELP] Commands:")
            print("  heartbeat - Send heartbeat message")
            print("  broadcast <src_hex> <dst_hex> <message> - Broadcast ALM")
            print("  send <bridge_id> <src_hex> <dst_hex> <message> - Send ALM to bridge")
            print("  quit/exit - Stop the node")

    def _parse_hex_id(self, hex_str: str) -> int:
        """Parse a hex ID string with or without 0x prefix.

        Args:
            hex_str: Hex string like "0xabcd1234" or "abcd1234"

        Returns:
            The parsed integer value

        Raises:
            ValueError: If the string is not a valid hex number
        """
        if hex_str.lower().startswith("0x"):
            hex_str = hex_str[2:]
        return int(hex_str, 16)

    async def _send_heartbeat(self) -> None:
        """Send a heartbeat message."""
        heartbeat = HeartbeatMessage()
        heartbeat._bridge_id = self._bridge_id
        heartbeat._timestamp = int(time.time())

        print(f"[TX] Sent heartbeat: bridge_id={self._bridge_id}")
        self._logger.debug(f"Sending heartbeat: {heartbeat}")

        if self._message_handler:
            await self._message_handler(heartbeat)
        else:
            self._logger.warning("No message handler set, message not forwarded")

    async def _send_alm(self, dest_bridge: int, src_id: int, dst_id: int, message_text: str) -> None:
        """Create and send an access layer backbone message.

        Args:
            dest_bridge: Destination bridge ID (0 for broadcast)
            src_id: Access layer source node ID
            dst_id: Access layer destination node ID
            message_text: Text content of the message
        """
        alm = AccessLayerBackboneMessage()
        alm._access_layer_source = src_id
        alm._access_layer_destination = dst_id
        alm._source_bridge_id = self._bridge_id
        alm._timestamp = int(time.time())
        alm._payload_data = message_text.encode("utf-8")

        dest_str = "broadcast" if dest_bridge == BACKBONE_BROADCAST_DEST else f"bridge {dest_bridge}"
        print(f"[TX] Sent ALM to {dest_str}: src={src_id:#010x} dst={dst_id:#010x}: {message_text}")
        self._logger.debug(f"Sending ALM: {alm}")

        if self._message_handler:
            await self._message_handler(alm)
        else:
            self._logger.warning("No message handler set, message not forwarded")

    async def send_backbone_message(self, message: BackboneMessage, destination_node: int) -> None:
        """Print a received backbone message to stdout.

        Args:
            message: The backbone message to send/display
            destination_node: The destination bridge ID
        """
        dest_str = "broadcast" if destination_node == BACKBONE_BROADCAST_DEST else f"bridge {destination_node}"

        if message._message_type == BackboneMessageType.HEARTBEAT:
            hb = message
            print(
                f"[RX] type=HEARTBEAT to={dest_str} "
                f"bridge_id={hb._bridge_id} timestamp={hb._timestamp}"
            )
        elif message._message_type == BackboneMessageType.ACCESS_LAYER_MESSAGE:
            alm = message
            try:
                payload_text = alm._payload_data.decode("utf-8")
            except (UnicodeDecodeError, AttributeError):
                payload_text = alm._payload_data.hex() if hasattr(alm, "_payload_data") else "<no payload>"
            print(
                f"[RX] type=ACCESS_LAYER_MESSAGE to={dest_str} "
                f"src={alm._access_layer_source:#010x} "
                f"dst={alm._access_layer_destination:#010x} "
                f"bridge={alm._source_bridge_id}: {payload_text}"
            )
        else:
            print(f"[RX] type={message._message_type.name if message._message_type else 'UNKNOWN'} to={dest_str}")

        self._logger.debug(f"Received backbone message: {message}")


# Register with the configuration system
ConfigParser.register_access_node_type("console", ConsoleConfigParser)
ConfigParser.register_backbone_node_type("console", ConsoleBackboneConfigParser)
