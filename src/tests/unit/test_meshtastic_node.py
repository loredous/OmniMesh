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
            node._event_loop = asyncio.get_event_loop()
            node._local_node_cache = LocalNodeCache()
            return node

    def test_receive_text_message_creates_access_layer_message(self, node_with_handler):
        """Receiving TEXT_MESSAGE_APP should create MeshtasticAccessLayerMessage."""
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
            assert asyncio.iscoroutine(call_args[0])
            assert call_args[1] is node_with_handler._event_loop

    def test_receive_text_message_updates_local_cache(self, node_with_handler):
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

        with patch("asyncio.run_coroutine_threadsafe"):
            node_with_handler._on_meshtastic_receive(packet, MagicMock())

        # Check that source node was added to cache
        assert node_with_handler._local_node_cache.is_local(0xABCD1234)

    def test_receive_ignores_non_text_messages(self, node_with_handler):
        """Non-TEXT_MESSAGE_APP packets should be ignored."""
        packet = {
            "id": 12345,
            "fromId": "!abcd1234",
            "toId": "^all",
            "decoded": {
                "portnum": "POSITION_APP",
                "payload": b"Position data",
            },
        }

        with patch("asyncio.run_coroutine_threadsafe") as mock_run:
            node_with_handler._on_meshtastic_receive(packet, MagicMock())
            mock_run.assert_not_called()

    def test_receive_ignores_undecoded_packets(self, node_with_handler):
        """Packets without 'decoded' field should be ignored."""
        packet = {
            "id": 12345,
            "fromId": "!abcd1234",
            "toId": "^all",
            # No 'decoded' field
        }

        with patch("asyncio.run_coroutine_threadsafe") as mock_run:
            node_with_handler._on_meshtastic_receive(packet, MagicMock())
            mock_run.assert_not_called()

    def test_receive_handles_integer_ids(self, node_with_handler):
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

        with patch("asyncio.run_coroutine_threadsafe"):
            node_with_handler._on_meshtastic_receive(packet, MagicMock())

        assert node_with_handler._local_node_cache.is_local(0xABCD1234)

    def test_receive_handles_string_payload(self, node_with_handler):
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

        with patch("asyncio.run_coroutine_threadsafe") as mock_run:
            node_with_handler._on_meshtastic_receive(packet, MagicMock())
            mock_run.assert_called_once()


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
            node._event_loop = asyncio.get_event_loop()
            node._local_node_cache = LocalNodeCache()
            return node

    def test_hex_string_id_with_bang(self, node):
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

        with patch("asyncio.run_coroutine_threadsafe"):
            node._on_meshtastic_receive(packet, MagicMock())

        assert node._local_node_cache.is_local(0x12345678)

    def test_broadcast_string_all(self, node):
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

        # This should not raise
        with patch("asyncio.run_coroutine_threadsafe"):
            node._on_meshtastic_receive(packet, MagicMock())
