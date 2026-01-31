"""Unit tests for MeshtasticAccessNode."""

import asyncio
from unittest.mock import MagicMock, patch, AsyncMock

import pytest

from omnimesh.cache import LocalNodeCache
from omnimesh.messaging.omnimesh import AccessLayerMessage
from omnimesh.nodes.meshtastic.node import MeshtasticAccessNode
from omnimesh.nodes.meshtastic.message import (
    MeshtasticAccessLayerMessage,
    MESHTASTIC_BROADCAST_ADDR,
)


class TestMeshtasticAccessNodeInit:
    """Tests for MeshtasticAccessNode initialization."""

    def test_init_with_defaults(self):
        """Node should initialize with default serial connection."""
        with patch("omnimesh.nodes.meshtastic.node.pub"):
            node = MeshtasticAccessNode()
            assert node._connect_method == "serial"
            assert node._address is None
            assert node._interface is None

    def test_init_with_serial(self):
        """Node should accept serial connection parameters."""
        with patch("omnimesh.nodes.meshtastic.node.pub"):
            node = MeshtasticAccessNode(connect_method="serial", address="/dev/ttyUSB0")
            assert node._connect_method == "serial"
            assert node._address == "/dev/ttyUSB0"

    def test_init_with_tcp(self):
        """Node should accept TCP connection parameters."""
        with patch("omnimesh.nodes.meshtastic.node.pub"):
            node = MeshtasticAccessNode(connect_method="tcp", address="192.168.1.100")
            assert node._connect_method == "tcp"
            assert node._address == "192.168.1.100"


class TestMeshtasticAccessNodeLifecycle:
    """Tests for MeshtasticAccessNode start/stop lifecycle."""

    @pytest.fixture
    def node(self):
        """Create a node with mocked pubsub."""
        with patch("omnimesh.nodes.meshtastic.node.pub"):
            node = MeshtasticAccessNode(connect_method="serial", address="/dev/ttyUSB0")
            return node

    @pytest.mark.asyncio
    async def test_start_creates_serial_interface(self, node):
        """Starting node with serial method should create SerialInterface."""
        mock_serial = MagicMock()
        with patch("omnimesh.nodes.meshtastic.node.meshtastic.serial_interface.SerialInterface", return_value=mock_serial):
            with patch("omnimesh.nodes.meshtastic.node.pub") as mock_pub:
                await node.start()
                assert node._interface == mock_serial
                # Verify pubsub subscriptions
                assert mock_pub.subscribe.call_count == 3

    @pytest.mark.asyncio
    async def test_start_creates_tcp_interface(self):
        """Starting node with TCP method should create TCPInterface."""
        with patch("omnimesh.nodes.meshtastic.node.pub"):
            node = MeshtasticAccessNode(connect_method="tcp", address="192.168.1.100")

        mock_tcp = MagicMock()
        with patch("omnimesh.nodes.meshtastic.node.meshtastic.tcp_interface.TCPInterface", return_value=mock_tcp):
            with patch("omnimesh.nodes.meshtastic.node.pub") as mock_pub:
                await node.start()
                assert node._interface == mock_tcp

    @pytest.mark.asyncio
    async def test_stop_closes_interface(self, node):
        """Stopping node should close interface and unsubscribe."""
        mock_interface = MagicMock()
        node._interface = mock_interface

        with patch("omnimesh.nodes.meshtastic.node.pub") as mock_pub:
            await node.stop()
            mock_interface.close.assert_called_once()
            assert node._interface is None
            assert mock_pub.unsubscribe.call_count == 3


class TestMeshtasticAccessNodeReceive:
    """Tests for MeshtasticAccessNode message reception."""

    @pytest.fixture
    def node_with_handler(self):
        """Create a node with a mock message handler."""
        with patch("omnimesh.nodes.meshtastic.node.pub"):
            node = MeshtasticAccessNode()
            node._message_handler = AsyncMock()
            loop = asyncio.new_event_loop()
            node._event_loop = loop
            node._local_node_cache = LocalNodeCache()
            try:
                yield node
            finally:
                loop.close()

    def test_receive_schedules_async_handler(self, node_with_handler):
        """Sync receive wrapper should schedule async handler on event loop."""
        packet = {
            "id": 12345,
            "fromId": "!abcd1234",
            "toId": "^all",
            "decoded": {
                "portnum": "TEXT_MESSAGE_APP",
                "payload": b"Hello world",
            },
        }

        with patch("asyncio.run_coroutine_threadsafe") as mock_run:
            node_with_handler._on_meshtastic_receive(packet, MagicMock())

            # Verify handler was scheduled on the event loop
            mock_run.assert_called_once()
            # The first argument should be the scheduled coroutine
            # and the second argument should be the node's event loop.
            call_args = mock_run.call_args[0]
            coro = call_args[0]
            assert asyncio.iscoroutine(coro)
            assert call_args[1] is node_with_handler._event_loop
            # Close the coroutine to prevent "never awaited" warning
            coro.close()

    @pytest.mark.asyncio
    async def test_receive_text_message_calls_handler(self, node_with_handler):
        """Receiving TEXT_MESSAGE_APP should call message handler."""
        packet = {
            "id": 12345,
            "fromId": "!abcd1234",
            "toId": "^all",
            "decoded": {
                "portnum": "TEXT_MESSAGE_APP",
                "payload": b"Hello world",
            },
        }

        await node_with_handler._on_meshtastic_receive_async(packet)

        # Verify handler was called with the message
        node_with_handler._message_handler.assert_called_once()
        call_args = node_with_handler._message_handler.call_args[0]
        msg = call_args[0]
        assert isinstance(msg, MeshtasticAccessLayerMessage)
        assert msg.message_id == 12345
        assert msg.source_id == 0xABCD1234

    @pytest.mark.asyncio
    async def test_receive_text_message_updates_local_cache(self, node_with_handler):
        """Receiving a message should update local node cache with source."""
        packet = {
            "id": 12345,
            "fromId": "!abcd1234",
            "toId": "^all",
            "decoded": {
                "portnum": "TEXT_MESSAGE_APP",
                "payload": b"Hello",
            },
        }

        await node_with_handler._on_meshtastic_receive_async(packet)

        # Check that source node was added to cache
        assert node_with_handler._local_node_cache.is_local(0xABCD1234)

    @pytest.mark.asyncio
    async def test_receive_forwards_all_portnums_to_handler(self, node_with_handler):
        """All decoded packets should be forwarded; classification handles filtering."""
        packet = {
            "id": 12345,
            "fromId": "!abcd1234",
            "toId": "^all",
            "decoded": {
                "portnum": "POSITION_APP",
                "payload": b"Position data",
            },
        }

        await node_with_handler._on_meshtastic_receive_async(packet)

        # Handler should be called - classification determines if it's bridgeable
        node_with_handler._message_handler.assert_called_once()
        msg = node_with_handler._message_handler.call_args[0][0]
        assert msg.portnum == "POSITION_APP"

    @pytest.mark.asyncio
    async def test_receive_ignores_undecoded_packets(self, node_with_handler):
        """Packets without 'decoded' field should be ignored."""
        packet = {
            "id": 12345,
            "fromId": "!abcd1234",
            "toId": "^all",
            # No 'decoded' field
        }

        await node_with_handler._on_meshtastic_receive_async(packet)

        node_with_handler._message_handler.assert_not_called()

    @pytest.mark.asyncio
    async def test_receive_handles_integer_ids(self, node_with_handler):
        """Node IDs as integers should be handled correctly."""
        packet = {
            "id": 12345,
            "from": 0xABCD1234,
            "to": 0xFFFFFFFF,
            "decoded": {
                "portnum": "TEXT_MESSAGE_APP",
                "payload": b"Hello",
            },
        }

        await node_with_handler._on_meshtastic_receive_async(packet)

        assert node_with_handler._local_node_cache.is_local(0xABCD1234)

    @pytest.mark.asyncio
    async def test_receive_handles_string_payload(self, node_with_handler):
        """String payloads should be encoded to bytes."""
        packet = {
            "id": 12345,
            "fromId": "!abcd1234",
            "toId": "^all",
            "decoded": {
                "portnum": "TEXT_MESSAGE_APP",
                "payload": "Hello string",
            },
        }

        await node_with_handler._on_meshtastic_receive_async(packet)

        node_with_handler._message_handler.assert_called_once()
        msg = node_with_handler._message_handler.call_args[0][0]
        assert msg.message == b"Hello string"


class TestMeshtasticAccessNodeSend:
    """Tests for MeshtasticAccessNode message sending."""

    @pytest.fixture
    def node_with_interface(self):
        """Create a node with a mock interface."""
        with patch("omnimesh.nodes.meshtastic.node.pub"):
            node = MeshtasticAccessNode()
            node._interface = MagicMock()
            return node

    @pytest.mark.asyncio
    async def test_send_broadcast_message(self, node_with_interface):
        """Broadcast messages should be sent without destination."""
        message = AccessLayerMessage(
            message_id=1,
            source_id=0x12345678,
            dest_id=MESHTASTIC_BROADCAST_ADDR,
            rx_timestamp=1000,
            message=b"Hello broadcast",
        )

        await node_with_interface.send_access_layer_message(message)

        node_with_interface._interface.sendText.assert_called_once_with("Hello broadcast")

    @pytest.mark.asyncio
    async def test_send_private_message(self, node_with_interface):
        """Private messages should be sent to specific destination."""
        message = AccessLayerMessage(
            message_id=2,
            source_id=0x12345678,
            dest_id=0xABCD1234,
            rx_timestamp=1000,
            message=b"Hello private",
        )

        await node_with_interface.send_access_layer_message(message)

        node_with_interface._interface.sendText.assert_called_once_with(
            "Hello private",
            destinationId="!abcd1234"
        )

    @pytest.mark.asyncio
    async def test_send_without_interface_logs_error(self):
        """Sending without connected interface should log error."""
        with patch("omnimesh.nodes.meshtastic.node.pub"):
            node = MeshtasticAccessNode()
            node._interface = None

        message = AccessLayerMessage(
            message_id=1,
            source_id=100,
            dest_id=200,
            rx_timestamp=1000,
            message=b"Test",
        )

        # Should not raise, just log error
        await node.send_access_layer_message(message)

    @pytest.mark.asyncio
    async def test_send_handles_interface_error(self, node_with_interface):
        """Interface errors during send should be caught and logged."""
        node_with_interface._interface.sendText.side_effect = Exception("Connection lost")

        message = AccessLayerMessage(
            message_id=1,
            source_id=100,
            dest_id=MESHTASTIC_BROADCAST_ADDR,
            rx_timestamp=1000,
            message=b"Test",
        )

        # Should not raise
        await node_with_interface.send_access_layer_message(message)


class TestMeshtasticAccessNodeIdConversion:
    """Tests for node ID string/int conversion."""

    @pytest.fixture
    def node(self):
        """Create a node for testing."""
        with patch("omnimesh.nodes.meshtastic.node.pub"):
            node = MeshtasticAccessNode()
            node._message_handler = AsyncMock()
            loop = asyncio.new_event_loop()
            node._event_loop = loop
            node._local_node_cache = LocalNodeCache()
            try:
                yield node
            finally:
                loop.close()

    @pytest.mark.asyncio
    async def test_hex_string_id_with_bang(self, node):
        """IDs like '!abcd1234' should be converted to integers."""
        packet = {
            "id": 1,
            "fromId": "!12345678",
            "toId": "!87654321",
            "decoded": {
                "portnum": "TEXT_MESSAGE_APP",
                "payload": b"Test",
            },
        }

        await node._on_meshtastic_receive_async(packet)

        assert node._local_node_cache.is_local(0x12345678)
        # Verify dest_id was converted correctly
        msg = node._message_handler.call_args[0][0]
        assert msg.dest_id == 0x87654321

    @pytest.mark.asyncio
    async def test_broadcast_string_all(self, node):
        """'^all' should be converted to broadcast address."""
        packet = {
            "id": 1,
            "fromId": "!12345678",
            "toId": "^all",
            "decoded": {
                "portnum": "TEXT_MESSAGE_APP",
                "payload": b"Test",
            },
        }

        await node._on_meshtastic_receive_async(packet)

        # Verify dest_id was converted to broadcast address
        msg = node._message_handler.call_args[0][0]
        assert msg.dest_id == MESHTASTIC_BROADCAST_ADDR
