"""Unit tests for ConsoleAccessNode and ConsoleBackboneNode."""

import asyncio
from io import StringIO
from unittest.mock import AsyncMock, patch

import pytest

from omnimesh.config.config import ConfigParser
from omnimesh.messaging.omnimesh import (
    AccessLayerMessage,
    AccessLayerBackboneMessage,
    HeartbeatMessage,
    BROADCAST_ADDRESS,
)
from omnimesh.nodes.console.node import (
    ConsoleAccessNode,
    ConsoleConfigParser,
    ConsoleBackboneNode,
    ConsoleBackboneConfigParser,
    BACKBONE_BROADCAST_DEST,
)


class TestConsoleConfigParser:
    """Tests for ConsoleConfigParser."""

    def test_create_node_with_defaults(self):
        """Parser should create node with default values."""
        parser = ConsoleConfigParser()
        parser.parse({})

        node = parser.create_node()

        assert isinstance(node, ConsoleAccessNode)
        assert node._node_id == 0x12345678
        assert node._prompt == "> "

    def test_create_node_with_custom_values(self):
        """Parser should create node with custom configuration."""
        parser = ConsoleConfigParser()
        parser.parse({
            "node_id": 0xAABBCCDD,
            "prompt": "cmd> ",
        })

        node = parser.create_node()

        assert node._node_id == 0xAABBCCDD
        assert node._prompt == "cmd> "

    def test_validate_config_accepts_valid_types(self):
        """Validation should pass for correct types."""
        parser = ConsoleConfigParser()
        parser.parse({
            "node_id": 12345,
            "prompt": "test> ",
        })

        errors = parser.validate_config()

        assert len(errors) == 0

    def test_validate_config_rejects_invalid_node_id(self):
        """Validation should fail for non-integer node_id."""
        parser = ConsoleConfigParser()
        parser.parse({
            "node_id": "not_an_int",
        })

        errors = parser.validate_config()

        assert len(errors) == 1
        assert "node_id" in str(errors[0])

    def test_validate_config_rejects_invalid_prompt(self):
        """Validation should fail for non-string prompt."""
        parser = ConsoleConfigParser()
        parser.parse({
            "prompt": 123,
        })

        errors = parser.validate_config()

        assert len(errors) == 1
        assert "prompt" in str(errors[0])

    def test_generate_template_entry(self):
        """Template should include all optional fields with defaults."""
        template = ConsoleConfigParser.generate_template_entry()

        assert "node_id" in template
        assert "prompt" in template
        assert template["node_id"] == 0x12345678
        assert template["prompt"] == "> "

    def test_get_field_comments(self):
        """Field comments should describe all fields."""
        comments = ConsoleConfigParser.get_field_comments()

        # Should have comments for optional fields
        comment_text = "\n".join(comments)
        assert "node_id" in comment_text
        assert "prompt" in comment_text

    def test_registered_with_config_parser(self):
        """Console type should be registered with ConfigParser."""
        assert "console" in ConfigParser._access_node_types
        assert ConfigParser._access_node_types["console"] == ConsoleConfigParser


class TestConsoleAccessNodeInit:
    """Tests for ConsoleAccessNode initialization."""

    def test_init_with_defaults(self):
        """Node should initialize with default values."""
        node = ConsoleAccessNode()

        assert node._node_id == 0x12345678
        assert node._prompt == "> "
        assert node._running is False
        assert node._message_handler is None

    def test_init_with_custom_values(self):
        """Node should accept custom initialization parameters."""
        node = ConsoleAccessNode(node_id=0xDEADBEEF, prompt="test> ")

        assert node._node_id == 0xDEADBEEF
        assert node._prompt == "test> "

    def test_repr(self):
        """__repr__ should include relevant state."""
        node = ConsoleAccessNode(node_id=0xABCD1234)

        repr_str = repr(node)

        assert "ConsoleAccessNode" in repr_str
        assert "0xabcd1234" in repr_str
        assert "running=False" in repr_str


class TestConsoleAccessNodeLifecycle:
    """Tests for ConsoleAccessNode start/stop lifecycle."""

    @pytest.fixture
    def node(self):
        """Create a console node for testing."""
        return ConsoleAccessNode()

    @pytest.mark.asyncio
    async def test_start_creates_input_task(self, node):
        """Starting node should create input reading task."""
        with patch.object(node, "_input_loop", new_callable=AsyncMock):
            await node.start()

            assert node._running is True
            assert node._input_task is not None
            assert node._executor is not None

            await node.stop()

    @pytest.mark.asyncio
    async def test_stop_cancels_input_task(self, node):
        """Stopping node should cancel input task and shutdown executor."""
        with patch.object(node, "_input_loop", new_callable=AsyncMock):
            await node.start()
            await node.stop()

            assert node._running is False
            assert node._input_task is None
            assert node._executor is None


class TestConsoleAccessNodeCommands:
    """Tests for ConsoleAccessNode command processing."""

    @pytest.fixture
    def node_with_handler(self):
        """Create a node with a mock message handler."""
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        node = ConsoleAccessNode(node_id=0xABCD1234)
        node._message_handler = AsyncMock()
        node._event_loop = loop
        try:
            yield node
        finally:
            loop.close()

    @pytest.mark.asyncio
    async def test_broadcast_command(self, node_with_handler):
        """Broadcast command should send to broadcast address."""
        with patch("sys.stdout", new_callable=StringIO):
            await node_with_handler._process_command("broadcast Hello World")

        node_with_handler._message_handler.assert_called_once()
        message = node_with_handler._message_handler.call_args[0][0]
        assert message.dest_id == BROADCAST_ADDRESS
        assert message.source_id == 0xABCD1234
        assert message.message == b"Hello World"

    @pytest.mark.asyncio
    async def test_send_command_with_0x_prefix(self, node_with_handler):
        """Send command should parse hex with 0x prefix."""
        with patch("sys.stdout", new_callable=StringIO):
            await node_with_handler._process_command("send 0xDEADBEEF Test message")

        node_with_handler._message_handler.assert_called_once()
        message = node_with_handler._message_handler.call_args[0][0]
        assert message.dest_id == 0xDEADBEEF
        assert message.message == b"Test message"

    @pytest.mark.asyncio
    async def test_send_command_without_0x_prefix(self, node_with_handler):
        """Send command should parse hex without 0x prefix."""
        with patch("sys.stdout", new_callable=StringIO):
            await node_with_handler._process_command("send DEADBEEF Test message")

        node_with_handler._message_handler.assert_called_once()
        message = node_with_handler._message_handler.call_args[0][0]
        assert message.dest_id == 0xDEADBEEF

    @pytest.mark.asyncio
    async def test_send_command_case_insensitive(self, node_with_handler):
        """Send command should be case insensitive."""
        with patch("sys.stdout", new_callable=StringIO):
            await node_with_handler._process_command("SEND 0xabcd1234 message")

        node_with_handler._message_handler.assert_called_once()

    @pytest.mark.asyncio
    async def test_broadcast_command_case_insensitive(self, node_with_handler):
        """Broadcast command should be case insensitive."""
        with patch("sys.stdout", new_callable=StringIO):
            await node_with_handler._process_command("BROADCAST message")

        node_with_handler._message_handler.assert_called_once()

    @pytest.mark.asyncio
    async def test_quit_command(self, node_with_handler):
        """Quit command should set running to False."""
        node_with_handler._running = True

        with patch("sys.stdout", new_callable=StringIO):
            await node_with_handler._process_command("quit")

        assert node_with_handler._running is False

    @pytest.mark.asyncio
    async def test_exit_command(self, node_with_handler):
        """Exit command should set running to False."""
        node_with_handler._running = True

        with patch("sys.stdout", new_callable=StringIO):
            await node_with_handler._process_command("exit")

        assert node_with_handler._running is False

    @pytest.mark.asyncio
    async def test_unknown_command_prints_error(self, node_with_handler):
        """Unknown command should print error message."""
        stdout = StringIO()
        with patch("sys.stdout", stdout):
            await node_with_handler._process_command("unknown_cmd")

        output = stdout.getvalue()
        assert "[ERROR]" in output
        assert "Unknown command" in output

    @pytest.mark.asyncio
    async def test_send_missing_args_prints_error(self, node_with_handler):
        """Send without enough args should print usage."""
        stdout = StringIO()
        with patch("sys.stdout", stdout):
            await node_with_handler._process_command("send 0x1234")

        output = stdout.getvalue()
        assert "[ERROR]" in output
        assert "Usage" in output

    @pytest.mark.asyncio
    async def test_broadcast_missing_message_prints_error(self, node_with_handler):
        """Broadcast without message should print usage."""
        stdout = StringIO()
        with patch("sys.stdout", stdout):
            await node_with_handler._process_command("broadcast")

        output = stdout.getvalue()
        assert "[ERROR]" in output
        assert "Usage" in output

    @pytest.mark.asyncio
    async def test_send_invalid_hex_prints_error(self, node_with_handler):
        """Send with invalid hex should print error."""
        stdout = StringIO()
        with patch("sys.stdout", stdout):
            await node_with_handler._process_command("send not_hex message")

        output = stdout.getvalue()
        assert "[ERROR]" in output
        assert "Invalid destination ID" in output

    @pytest.mark.asyncio
    async def test_empty_command_ignored(self, node_with_handler):
        """Empty command should be ignored without error."""
        stdout = StringIO()
        with patch("sys.stdout", stdout):
            await node_with_handler._process_command("")

        node_with_handler._message_handler.assert_not_called()
        assert stdout.getvalue() == ""


class TestConsoleAccessNodeMessageHandling:
    """Tests for ConsoleAccessNode message sending and receiving."""

    @pytest.fixture
    def node(self):
        """Create a console node for testing."""
        return ConsoleAccessNode(node_id=0xABCD1234)

    def test_parse_hex_id_with_prefix(self, node):
        """Should parse hex with 0x prefix."""
        assert node._parse_hex_id("0xDEADBEEF") == 0xDEADBEEF
        assert node._parse_hex_id("0xabcd") == 0xABCD

    def test_parse_hex_id_without_prefix(self, node):
        """Should parse hex without prefix."""
        assert node._parse_hex_id("DEADBEEF") == 0xDEADBEEF
        assert node._parse_hex_id("abcd") == 0xABCD

    def test_parse_hex_id_invalid(self, node):
        """Should raise ValueError for invalid hex."""
        with pytest.raises(ValueError):
            node._parse_hex_id("not_hex")

    def test_generate_message_id_unique(self, node):
        """Message IDs should be unique."""
        ids = [node._generate_message_id() for _ in range(100)]
        assert len(set(ids)) == 100

    @pytest.mark.asyncio
    async def test_send_access_layer_message_prints_to_stdout(self, node):
        """Received messages should be printed to stdout."""
        message = AccessLayerMessage(
            message_id=12345,
            source_id=0xAABBCCDD,
            dest_id=0xFFFFFFFF,
            rx_timestamp=1234567890,
            message=b"Hello from mesh",
        )

        stdout = StringIO()
        with patch("sys.stdout", stdout):
            await node.send_access_layer_message(message)

        output = stdout.getvalue()
        assert "[RX]" in output
        assert "id=12345" in output
        assert "0xaabbccdd" in output
        assert "0xffffffff" in output
        assert "Hello from mesh" in output

    @pytest.mark.asyncio
    async def test_send_access_layer_message_handles_binary(self, node):
        """Non-UTF8 messages should be printed as hex."""
        message = AccessLayerMessage(
            message_id=12345,
            source_id=0xAABBCCDD,
            dest_id=0xFFFFFFFF,
            rx_timestamp=1234567890,
            message=b"\xff\xfe\xfd",
        )

        stdout = StringIO()
        with patch("sys.stdout", stdout):
            await node.send_access_layer_message(message)

        output = stdout.getvalue()
        assert "fffefd" in output

    @pytest.mark.asyncio
    async def test_tx_output_format(self, node):
        """TX messages should have correct output format."""
        node._message_handler = AsyncMock()

        stdout = StringIO()
        with patch("sys.stdout", stdout):
            await node._send_message(0xDEADBEEF, "Hello")

        output = stdout.getvalue()
        assert "[TX]" in output
        assert "0xdeadbeef" in output
        assert "Hello" in output

    @pytest.mark.asyncio
    async def test_tx_broadcast_output_format(self, node):
        """TX broadcast messages should show 'broadcast'."""
        node._message_handler = AsyncMock()

        stdout = StringIO()
        with patch("sys.stdout", stdout):
            await node._send_message(BROADCAST_ADDRESS, "Hello all")

        output = stdout.getvalue()
        assert "[TX]" in output
        assert "broadcast" in output

    @pytest.mark.asyncio
    async def test_send_without_handler_logs_warning(self, node):
        """Sending without handler should log warning."""
        node._message_handler = None

        with patch("sys.stdout", new_callable=StringIO):
            with patch.object(node._logger, "warning") as mock_warning:
                await node._send_message(0x1234, "test")

        mock_warning.assert_called_once()
        assert "No message handler" in mock_warning.call_args[0][0]


class TestConsoleAccessNodeInputLoop:
    """Tests for ConsoleAccessNode input loop."""

    @pytest.fixture
    def node(self):
        """Create a console node for testing."""
        node = ConsoleAccessNode()
        node._running = True
        return node

    def test_read_line_sync_returns_input(self, node):
        """Should return input line from stdin."""
        stdin = StringIO("test input\n")
        stdout = StringIO()

        with patch("sys.stdin", stdin), patch("sys.stdout", stdout):
            result = node._read_line_sync()

        assert result == "test input\n"
        assert node._prompt in stdout.getvalue()

    def test_read_line_sync_returns_none_on_eof(self, node):
        """Should return None on EOF."""
        stdin = StringIO("")  # Empty = EOF
        stdout = StringIO()

        with patch("sys.stdin", stdin), patch("sys.stdout", stdout):
            result = node._read_line_sync()

        assert result is None


# =============================================================================
# ConsoleBackboneNode Tests
# =============================================================================


class TestConsoleBackboneConfigParser:
    """Tests for ConsoleBackboneConfigParser."""

    def test_create_node_with_defaults(self):
        """Parser should create node with default values."""
        parser = ConsoleBackboneConfigParser()
        parser.parse({})

        node = parser.create_node()

        assert isinstance(node, ConsoleBackboneNode)
        assert node._bridge_id == 1
        assert node._prompt == "backbone> "

    def test_create_node_with_custom_values(self):
        """Parser should create node with custom configuration."""
        parser = ConsoleBackboneConfigParser()
        parser.parse({
            "bridge_id": 42,
            "prompt": "bb> ",
        })

        node = parser.create_node()

        assert node._bridge_id == 42
        assert node._prompt == "bb> "

    def test_validate_config_accepts_valid_types(self):
        """Validation should pass for correct types."""
        parser = ConsoleBackboneConfigParser()
        parser.parse({
            "bridge_id": 123,
            "prompt": "test> ",
        })

        errors = parser.validate_config()

        assert len(errors) == 0

    def test_validate_config_rejects_invalid_bridge_id(self):
        """Validation should fail for non-integer bridge_id."""
        parser = ConsoleBackboneConfigParser()
        parser.parse({
            "bridge_id": "not_an_int",
        })

        errors = parser.validate_config()

        assert len(errors) == 1
        assert "bridge_id" in str(errors[0])

    def test_generate_template_entry(self):
        """Template should include all optional fields with defaults."""
        template = ConsoleBackboneConfigParser.generate_template_entry()

        assert "bridge_id" in template
        assert "prompt" in template
        assert template["bridge_id"] == 1
        assert template["prompt"] == "backbone> "

    def test_registered_with_config_parser(self):
        """Console type should be registered as backbone node with ConfigParser."""
        assert "console" in ConfigParser._backbone_node_types
        assert ConfigParser._backbone_node_types["console"] == ConsoleBackboneConfigParser


class TestConsoleBackboneNodeInit:
    """Tests for ConsoleBackboneNode initialization."""

    def test_init_with_defaults(self):
        """Node should initialize with default values."""
        node = ConsoleBackboneNode()

        assert node._bridge_id == 1
        assert node._prompt == "backbone> "
        assert node._running is False
        assert node._message_handler is None

    def test_init_with_custom_values(self):
        """Node should accept custom initialization parameters."""
        node = ConsoleBackboneNode(bridge_id=99, prompt="test> ")

        assert node._bridge_id == 99
        assert node._prompt == "test> "

    def test_repr(self):
        """__repr__ should include relevant state."""
        node = ConsoleBackboneNode(bridge_id=42)

        repr_str = repr(node)

        assert "ConsoleBackboneNode" in repr_str
        assert "bridge_id=42" in repr_str
        assert "running=False" in repr_str


class TestConsoleBackboneNodeLifecycle:
    """Tests for ConsoleBackboneNode start/stop lifecycle."""

    @pytest.fixture
    def node(self):
        """Create a console backbone node for testing."""
        return ConsoleBackboneNode()

    @pytest.mark.asyncio
    async def test_start_creates_input_task(self, node):
        """Starting node should create input reading task."""
        with patch.object(node, "_input_loop", new_callable=AsyncMock):
            await node.start()

            assert node._running is True
            assert node._input_task is not None
            assert node._executor is not None

            await node.stop()

    @pytest.mark.asyncio
    async def test_stop_cancels_input_task(self, node):
        """Stopping node should cancel input task and shutdown executor."""
        with patch.object(node, "_input_loop", new_callable=AsyncMock):
            await node.start()
            await node.stop()

            assert node._running is False
            assert node._input_task is None
            assert node._executor is None


class TestConsoleBackboneNodeCommands:
    """Tests for ConsoleBackboneNode command processing."""

    @pytest.fixture
    def node_with_handler(self):
        """Create a node with a mock message handler."""
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        node = ConsoleBackboneNode(bridge_id=42)
        node._message_handler = AsyncMock()
        node._event_loop = loop
        try:
            yield node
        finally:
            loop.close()

    @pytest.mark.asyncio
    async def test_heartbeat_command(self, node_with_handler):
        """Heartbeat command should send a heartbeat message."""
        with patch("sys.stdout", new_callable=StringIO):
            await node_with_handler._process_command("heartbeat")

        node_with_handler._message_handler.assert_called_once()
        message = node_with_handler._message_handler.call_args[0][0]
        assert isinstance(message, HeartbeatMessage)
        assert message._bridge_id == 42

    @pytest.mark.asyncio
    async def test_broadcast_command(self, node_with_handler):
        """Broadcast command should send ALM to broadcast destination."""
        with patch("sys.stdout", new_callable=StringIO):
            await node_with_handler._process_command("broadcast 0x1234 0x5678 Hello World")

        node_with_handler._message_handler.assert_called_once()
        message = node_with_handler._message_handler.call_args[0][0]
        assert isinstance(message, AccessLayerBackboneMessage)
        assert message._access_layer_source == 0x1234
        assert message._access_layer_destination == 0x5678
        assert message._payload_data == b"Hello World"
        assert message._source_bridge_id == 42

    @pytest.mark.asyncio
    async def test_send_command(self, node_with_handler):
        """Send command should send ALM to specific bridge."""
        with patch("sys.stdout", new_callable=StringIO):
            await node_with_handler._process_command("send 5 0xAAAA 0xBBBB Test message")

        node_with_handler._message_handler.assert_called_once()
        message = node_with_handler._message_handler.call_args[0][0]
        assert isinstance(message, AccessLayerBackboneMessage)
        assert message._access_layer_source == 0xAAAA
        assert message._access_layer_destination == 0xBBBB
        assert message._payload_data == b"Test message"

    @pytest.mark.asyncio
    async def test_send_command_parses_hex_without_prefix(self, node_with_handler):
        """Send command should parse hex without 0x prefix."""
        with patch("sys.stdout", new_callable=StringIO):
            await node_with_handler._process_command("send 1 DEADBEEF CAFEBABE msg")

        node_with_handler._message_handler.assert_called_once()
        message = node_with_handler._message_handler.call_args[0][0]
        assert message._access_layer_source == 0xDEADBEEF
        assert message._access_layer_destination == 0xCAFEBABE

    @pytest.mark.asyncio
    async def test_quit_command(self, node_with_handler):
        """Quit command should set running to False."""
        node_with_handler._running = True

        with patch("sys.stdout", new_callable=StringIO):
            await node_with_handler._process_command("quit")

        assert node_with_handler._running is False

    @pytest.mark.asyncio
    async def test_exit_command(self, node_with_handler):
        """Exit command should set running to False."""
        node_with_handler._running = True

        with patch("sys.stdout", new_callable=StringIO):
            await node_with_handler._process_command("exit")

        assert node_with_handler._running is False

    @pytest.mark.asyncio
    async def test_unknown_command_prints_error(self, node_with_handler):
        """Unknown command should print error message."""
        stdout = StringIO()
        with patch("sys.stdout", stdout):
            await node_with_handler._process_command("unknown_cmd")

        output = stdout.getvalue()
        assert "[ERROR]" in output
        assert "Unknown command" in output

    @pytest.mark.asyncio
    async def test_broadcast_missing_args_prints_error(self, node_with_handler):
        """Broadcast without enough args should print usage."""
        stdout = StringIO()
        with patch("sys.stdout", stdout):
            await node_with_handler._process_command("broadcast 0x1234")

        output = stdout.getvalue()
        assert "[ERROR]" in output
        assert "Usage" in output

    @pytest.mark.asyncio
    async def test_send_missing_args_prints_error(self, node_with_handler):
        """Send without enough args should print usage."""
        stdout = StringIO()
        with patch("sys.stdout", stdout):
            await node_with_handler._process_command("send 1 0x1234 0x5678")

        output = stdout.getvalue()
        assert "[ERROR]" in output
        assert "Usage" in output

    @pytest.mark.asyncio
    async def test_broadcast_invalid_hex_prints_error(self, node_with_handler):
        """Broadcast with invalid hex should print error."""
        stdout = StringIO()
        with patch("sys.stdout", stdout):
            await node_with_handler._process_command("broadcast not_hex 0x1234 msg")

        output = stdout.getvalue()
        assert "[ERROR]" in output
        assert "Invalid ID" in output

    @pytest.mark.asyncio
    async def test_empty_command_ignored(self, node_with_handler):
        """Empty command should be ignored without error."""
        stdout = StringIO()
        with patch("sys.stdout", stdout):
            await node_with_handler._process_command("")

        node_with_handler._message_handler.assert_not_called()
        assert stdout.getvalue() == ""


class TestConsoleBackboneNodeMessageHandling:
    """Tests for ConsoleBackboneNode message sending and receiving."""

    @pytest.fixture
    def node(self):
        """Create a console backbone node for testing."""
        return ConsoleBackboneNode(bridge_id=42)

    def test_parse_hex_id_with_prefix(self, node):
        """Should parse hex with 0x prefix."""
        assert node._parse_hex_id("0xDEADBEEF") == 0xDEADBEEF

    def test_parse_hex_id_without_prefix(self, node):
        """Should parse hex without prefix."""
        assert node._parse_hex_id("DEADBEEF") == 0xDEADBEEF

    def test_parse_hex_id_invalid(self, node):
        """Should raise ValueError for invalid hex."""
        with pytest.raises(ValueError):
            node._parse_hex_id("not_hex")

    @pytest.mark.asyncio
    async def test_send_backbone_message_heartbeat(self, node):
        """Heartbeat messages should be printed correctly."""
        heartbeat = HeartbeatMessage()
        heartbeat._bridge_id = 99
        heartbeat._timestamp = 1234567890

        stdout = StringIO()
        with patch("sys.stdout", stdout):
            await node.send_backbone_message(heartbeat, BACKBONE_BROADCAST_DEST)

        output = stdout.getvalue()
        assert "[RX]" in output
        assert "type=HEARTBEAT" in output
        assert "bridge_id=99" in output
        assert "timestamp=1234567890" in output

    @pytest.mark.asyncio
    async def test_send_backbone_message_alm(self, node):
        """Access layer messages should be printed correctly."""
        alm = AccessLayerBackboneMessage()
        alm._access_layer_source = 0xAABBCCDD
        alm._access_layer_destination = 0xFFFFFFFF
        alm._source_bridge_id = 5
        alm._timestamp = 1234567890
        alm._payload_data = b"Hello from backbone"

        stdout = StringIO()
        with patch("sys.stdout", stdout):
            await node.send_backbone_message(alm, 3)

        output = stdout.getvalue()
        assert "[RX]" in output
        assert "type=ACCESS_LAYER_MESSAGE" in output
        assert "0xaabbccdd" in output
        assert "0xffffffff" in output
        assert "Hello from backbone" in output
        assert "bridge 3" in output

    @pytest.mark.asyncio
    async def test_send_backbone_message_alm_binary_payload(self, node):
        """Non-UTF8 payloads should be printed as hex."""
        alm = AccessLayerBackboneMessage()
        alm._access_layer_source = 0x1234
        alm._access_layer_destination = 0x5678
        alm._source_bridge_id = 1
        alm._timestamp = 0
        alm._payload_data = b"\xff\xfe\xfd"

        stdout = StringIO()
        with patch("sys.stdout", stdout):
            await node.send_backbone_message(alm, BACKBONE_BROADCAST_DEST)

        output = stdout.getvalue()
        assert "fffefd" in output

    @pytest.mark.asyncio
    async def test_send_backbone_message_broadcast_dest(self, node):
        """Broadcast destination should show 'broadcast'."""
        heartbeat = HeartbeatMessage()
        heartbeat._bridge_id = 1
        heartbeat._timestamp = 0

        stdout = StringIO()
        with patch("sys.stdout", stdout):
            await node.send_backbone_message(heartbeat, BACKBONE_BROADCAST_DEST)

        output = stdout.getvalue()
        assert "to=broadcast" in output

    @pytest.mark.asyncio
    async def test_send_backbone_message_specific_dest(self, node):
        """Specific destination should show bridge ID."""
        heartbeat = HeartbeatMessage()
        heartbeat._bridge_id = 1
        heartbeat._timestamp = 0

        stdout = StringIO()
        with patch("sys.stdout", stdout):
            await node.send_backbone_message(heartbeat, 5)

        output = stdout.getvalue()
        assert "to=bridge 5" in output

    @pytest.mark.asyncio
    async def test_tx_heartbeat_output_format(self, node):
        """TX heartbeat should have correct output format."""
        node._message_handler = AsyncMock()

        stdout = StringIO()
        with patch("sys.stdout", stdout):
            await node._send_heartbeat()

        output = stdout.getvalue()
        assert "[TX]" in output
        assert "heartbeat" in output
        assert "bridge_id=42" in output

    @pytest.mark.asyncio
    async def test_tx_alm_output_format(self, node):
        """TX ALM should have correct output format."""
        node._message_handler = AsyncMock()

        stdout = StringIO()
        with patch("sys.stdout", stdout):
            await node._send_alm(BACKBONE_BROADCAST_DEST, 0xAAAA, 0xBBBB, "Test")

        output = stdout.getvalue()
        assert "[TX]" in output
        assert "ALM" in output
        assert "broadcast" in output
        assert "0x0000aaaa" in output
        assert "0x0000bbbb" in output

    @pytest.mark.asyncio
    async def test_send_without_handler_logs_warning(self, node):
        """Sending without handler should log warning."""
        node._message_handler = None

        with patch("sys.stdout", new_callable=StringIO):
            with patch.object(node._logger, "warning") as mock_warning:
                await node._send_heartbeat()

        mock_warning.assert_called_once()
        assert "No message handler" in mock_warning.call_args[0][0]


class TestConsoleBackboneNodeInputLoop:
    """Tests for ConsoleBackboneNode input loop."""

    @pytest.fixture
    def node(self):
        """Create a console backbone node for testing."""
        node = ConsoleBackboneNode()
        node._running = True
        return node

    def test_read_line_sync_returns_input(self, node):
        """Should return input line from stdin."""
        stdin = StringIO("test input\n")
        stdout = StringIO()

        with patch("sys.stdin", stdin), patch("sys.stdout", stdout):
            result = node._read_line_sync()

        assert result == "test input\n"
        assert node._prompt in stdout.getvalue()

    def test_read_line_sync_returns_none_on_eof(self, node):
        """Should return None on EOF."""
        stdin = StringIO("")  # Empty = EOF
        stdout = StringIO()

        with patch("sys.stdin", stdin), patch("sys.stdout", stdout):
            result = node._read_line_sync()

        assert result is None
