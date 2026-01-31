"""Unit tests for MeshcoreBackboneNode."""

import base64
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from omnimesh.messaging.omnimesh import HeartbeatMessage
from omnimesh.nodes.meshcore.node import (
    MeshcoreBackboneNode,
    MeshcoreConfigParser,
    MESHCORE_BROADCAST_DEST,
)


class TestMeshcoreBackboneNodeInit:
    """Tests for MeshcoreBackboneNode initialization."""

    def test_init_with_defaults(self):
        """Node should initialize with default serial connection."""
        node = MeshcoreBackboneNode()
        assert node._connect_method == "serial"
        assert node._address is None
        assert node._meshcore is None
        assert node._bridge_id_to_pubkey == {}
        assert node._pubkey_to_bridge_id == {}

    def test_init_with_serial(self):
        """Node should accept serial connection parameters."""
        node = MeshcoreBackboneNode(
            connect_method="serial", address="/dev/ttyUSB0"
        )
        assert node._connect_method == "serial"
        assert node._address == "/dev/ttyUSB0"

    def test_init_with_tcp(self):
        """Node should accept TCP connection parameters."""
        node = MeshcoreBackboneNode(
            connect_method="tcp", address="192.168.1.100:4403"
        )
        assert node._connect_method == "tcp"
        assert node._address == "192.168.1.100:4403"

    def test_init_with_ble(self):
        """Node should accept BLE connection parameters."""
        node = MeshcoreBackboneNode(
            connect_method="ble",
            address="AA:BB:CC:DD:EE:FF",
            ble_pin="1234",
        )
        assert node._connect_method == "ble"
        assert node._address == "AA:BB:CC:DD:EE:FF"
        assert node._ble_pin == "1234"

    def test_init_with_custom_channel(self):
        """Node should accept custom channel name."""
        node = MeshcoreBackboneNode(
            connect_method="serial",
            address="/dev/ttyUSB0",
            channel="custom_channel",
        )
        assert node._channel == "custom_channel"

    def test_init_default_channel(self):
        """Node should default to 'omnimesh' channel."""
        node = MeshcoreBackboneNode()
        assert node._channel == "omnimesh"


class TestMeshcoreBackboneNodeLifecycle:
    """Tests for MeshcoreBackboneNode start/stop lifecycle."""

    @pytest.fixture
    def node(self):
        """Create a node for testing."""
        return MeshcoreBackboneNode(
            connect_method="serial", address="/dev/ttyUSB0"
        )

    @pytest.mark.asyncio
    async def test_start_creates_serial_interface(self, node):
        """Starting node with serial method should create serial interface."""
        mock_meshcore = AsyncMock()
        mock_meshcore.subscribe = MagicMock(return_value="subscription_id")
        mock_meshcore.start_auto_message_fetching = AsyncMock()

        with patch(
            "omnimesh.nodes.meshcore.node.MeshCore.create_serial",
            new_callable=AsyncMock,
            return_value=mock_meshcore,
        ) as mock_create:
            await node.start()

            mock_create.assert_called_once_with(
                port="/dev/ttyUSB0",
                baudrate=115200,
                auto_reconnect=True,
                max_reconnect_attempts=5,
            )
            assert node._meshcore == mock_meshcore
            # Should subscribe to 4 events
            assert mock_meshcore.subscribe.call_count == 4
            mock_meshcore.start_auto_message_fetching.assert_called_once()

    @pytest.mark.asyncio
    async def test_start_creates_tcp_interface(self):
        """Starting node with TCP method should create TCP interface."""
        node = MeshcoreBackboneNode(
            connect_method="tcp", address="192.168.1.100:4403"
        )

        mock_meshcore = AsyncMock()
        mock_meshcore.subscribe = MagicMock(return_value="subscription_id")
        mock_meshcore.start_auto_message_fetching = AsyncMock()

        with patch(
            "omnimesh.nodes.meshcore.node.MeshCore.create_tcp",
            new_callable=AsyncMock,
            return_value=mock_meshcore,
        ) as mock_create:
            await node.start()

            mock_create.assert_called_once_with(
                host="192.168.1.100",
                port=4403,
                auto_reconnect=True,
                max_reconnect_attempts=5,
            )
            assert node._meshcore == mock_meshcore

    @pytest.mark.asyncio
    async def test_start_creates_ble_interface(self):
        """Starting node with BLE method should create BLE interface."""
        node = MeshcoreBackboneNode(
            connect_method="ble",
            address="AA:BB:CC:DD:EE:FF",
            ble_pin="1234",
        )

        mock_meshcore = AsyncMock()
        mock_meshcore.subscribe = MagicMock(return_value="subscription_id")
        mock_meshcore.start_auto_message_fetching = AsyncMock()

        with patch(
            "omnimesh.nodes.meshcore.node.MeshCore.create_ble",
            new_callable=AsyncMock,
            return_value=mock_meshcore,
        ) as mock_create:
            await node.start()

            mock_create.assert_called_once_with(
                address="AA:BB:CC:DD:EE:FF",
                pin="1234",
                auto_reconnect=True,
                max_reconnect_attempts=5,
            )

    @pytest.mark.asyncio
    async def test_stop_disconnects_interface(self, node):
        """Stopping node should disconnect and clean up."""
        mock_meshcore = AsyncMock()
        mock_meshcore.subscribe = MagicMock(return_value="sub_id")
        mock_meshcore.unsubscribe = MagicMock()
        mock_meshcore.start_auto_message_fetching = AsyncMock()
        mock_meshcore.stop_auto_message_fetching = AsyncMock()
        mock_meshcore.disconnect = AsyncMock()

        with patch(
            "omnimesh.nodes.meshcore.node.MeshCore.create_serial",
            new_callable=AsyncMock,
            return_value=mock_meshcore,
        ):
            await node.start()
            await node.stop()

            mock_meshcore.stop_auto_message_fetching.assert_called_once()
            assert mock_meshcore.unsubscribe.call_count == 4
            mock_meshcore.disconnect.assert_called_once()
            assert node._meshcore is None
            assert node._subscriptions == []

    @pytest.mark.asyncio
    async def test_start_without_address_raises_error(self):
        """Starting node without address should raise ValueError."""
        node = MeshcoreBackboneNode(connect_method="serial", address=None)

        with pytest.raises(ValueError, match="Address must be set"):
            await node.start()

    @pytest.mark.asyncio
    async def test_start_with_invalid_connect_method_raises_error(self):
        """Starting node with invalid connect method should raise ValueError."""
        node = MeshcoreBackboneNode(
            connect_method="invalid", address="/dev/ttyUSB0"
        )

        with pytest.raises(ValueError, match="Unknown connection method"):
            await node.start()


class TestMeshcoreBackboneNodeReceive:
    """Tests for MeshcoreBackboneNode message reception."""

    @pytest.fixture
    def node_with_handler(self):
        """Create a node with a mock message handler."""
        node = MeshcoreBackboneNode()
        node._meshcore = MagicMock()
        node._meshcore.is_connected = True
        node._message_handler = AsyncMock()
        return node

    @pytest.mark.asyncio
    async def test_process_valid_backbone_message(self, node_with_handler):
        """Valid backbone messages should be parsed and forwarded to handler."""
        # Create a heartbeat message
        heartbeat = HeartbeatMessage()
        heartbeat._bridge_id = 42
        heartbeat._timestamp = 1234567890
        serialized = heartbeat.serialize()
        encoded = base64.b64encode(serialized).decode("ascii")

        # Create a mock event
        event = MagicMock()
        event.payload = {
            "from": "abc123def456abc123def456abc123de",
            "msg": encoded,
        }

        await node_with_handler._process_meshcore_message(event)

        # Handler should be called with the parsed message
        node_with_handler._message_handler.assert_called_once()
        received_msg = node_with_handler._message_handler.call_args[0][0]
        assert isinstance(received_msg, HeartbeatMessage)
        assert received_msg._bridge_id == 42

    @pytest.mark.asyncio
    async def test_process_message_updates_bridge_mapping(self, node_with_handler):
        """Receiving a message should update bridge ID to pubkey mapping."""
        heartbeat = HeartbeatMessage()
        heartbeat._bridge_id = 42
        heartbeat._timestamp = 1234567890
        serialized = heartbeat.serialize()
        encoded = base64.b64encode(serialized).decode("ascii")

        pubkey = "abc123def456abc123def456abc123de"
        event = MagicMock()
        event.payload = {"from": pubkey, "msg": encoded}

        await node_with_handler._process_meshcore_message(event)

        assert node_with_handler._bridge_id_to_pubkey[42] == pubkey
        assert node_with_handler._pubkey_to_bridge_id[pubkey] == 42

    @pytest.mark.asyncio
    async def test_process_empty_message_ignored(self, node_with_handler):
        """Empty messages should be ignored."""
        event = MagicMock()
        event.payload = {}

        await node_with_handler._process_meshcore_message(event)

        node_with_handler._message_handler.assert_not_called()

    @pytest.mark.asyncio
    async def test_process_non_omnimesh_message_ignored(self, node_with_handler):
        """Non-OmniMesh messages should be ignored gracefully."""
        event = MagicMock()
        event.payload = {
            "from": "abc123",
            "msg": "This is not a valid backbone message",
        }

        await node_with_handler._process_meshcore_message(event)

        node_with_handler._message_handler.assert_not_called()

    @pytest.mark.asyncio
    async def test_process_invalid_base64_ignored(self, node_with_handler):
        """Invalid base64 should be ignored gracefully."""
        event = MagicMock()
        event.payload = {
            "from": "abc123",
            "msg": "!!!not_valid_base64!!!",
        }

        await node_with_handler._process_meshcore_message(event)

        node_with_handler._message_handler.assert_not_called()

    @pytest.mark.asyncio
    async def test_process_message_with_empty_pubkey_no_mapping(self, node_with_handler):
        """Messages with empty pubkey should not create bridge mappings."""
        heartbeat = HeartbeatMessage()
        heartbeat._bridge_id = 42
        heartbeat._timestamp = 1234567890
        serialized = heartbeat.serialize()
        encoded = base64.b64encode(serialized).decode("ascii")

        event = MagicMock()
        event.payload = {"from": "", "msg": encoded}

        await node_with_handler._process_meshcore_message(event)

        # Message should still be forwarded to handler
        node_with_handler._message_handler.assert_called_once()
        # But bridge mapping should not be created for empty pubkey
        assert 42 not in node_with_handler._bridge_id_to_pubkey
        assert "" not in node_with_handler._pubkey_to_bridge_id


class TestMeshcoreBackboneNodeSend:
    """Tests for MeshcoreBackboneNode message sending."""

    @pytest.fixture
    def node_with_interface(self):
        """Create a node with a mock interface."""
        node = MeshcoreBackboneNode()
        node._meshcore = MagicMock()
        node._meshcore.is_connected = True
        node._meshcore.commands = MagicMock()
        node._meshcore.commands.send_msg = AsyncMock()
        node._meshcore.commands.send_chan_msg = AsyncMock()
        return node

    @pytest.mark.asyncio
    async def test_send_broadcast_message(self, node_with_interface):
        """Broadcast messages should be sent to the configured channel."""
        heartbeat = HeartbeatMessage()
        heartbeat._bridge_id = 1
        heartbeat._timestamp = 1234567890

        await node_with_interface.send_backbone_message(
            heartbeat, MESHCORE_BROADCAST_DEST
        )

        # Should send to channel
        node_with_interface._meshcore.commands.send_chan_msg.assert_called_once()
        call_args = node_with_interface._meshcore.commands.send_chan_msg.call_args
        assert call_args.kwargs["chan"] == "omnimesh"

    @pytest.mark.asyncio
    async def test_send_to_known_bridge(self, node_with_interface):
        """Messages to known bridges should be sent directly."""
        # Register a known bridge
        node_with_interface.register_bridge(42, "known_pubkey")

        heartbeat = HeartbeatMessage()
        heartbeat._bridge_id = 1
        heartbeat._timestamp = 1234567890

        await node_with_interface.send_backbone_message(heartbeat, 42)

        # Should send to the specific pubkey
        node_with_interface._meshcore.commands.send_msg.assert_called_once()
        call_args = node_with_interface._meshcore.commands.send_msg.call_args
        assert call_args.kwargs["dst"] == "known_pubkey"

    @pytest.mark.asyncio
    async def test_send_to_unknown_bridge_broadcasts(self, node_with_interface):
        """Messages to unknown bridges should fall back to broadcast."""
        heartbeat = HeartbeatMessage()
        heartbeat._bridge_id = 1
        heartbeat._timestamp = 1234567890

        await node_with_interface.send_backbone_message(heartbeat, 999)

        # Should broadcast to channel
        node_with_interface._meshcore.commands.send_chan_msg.assert_called_once()
        call_args = node_with_interface._meshcore.commands.send_chan_msg.call_args
        assert call_args.kwargs["chan"] == "omnimesh"

    @pytest.mark.asyncio
    async def test_send_without_connection_logs_error(self):
        """Sending without connection should log error and not crash."""
        node = MeshcoreBackboneNode()
        node._meshcore = None

        heartbeat = HeartbeatMessage()
        heartbeat._bridge_id = 1
        heartbeat._timestamp = 1234567890

        # Should not raise
        await node.send_backbone_message(heartbeat, 0)

    @pytest.mark.asyncio
    async def test_send_message_encoding(self, node_with_interface):
        """Messages should be base64 encoded for transport."""
        node_with_interface.register_bridge(42, "known_pubkey")

        heartbeat = HeartbeatMessage()
        heartbeat._bridge_id = 1
        heartbeat._timestamp = 1234567890

        await node_with_interface.send_backbone_message(heartbeat, 42)

        call_args = node_with_interface._meshcore.commands.send_msg.call_args
        msg = call_args.kwargs["msg"]

        # Should be valid base64
        decoded = base64.b64decode(msg)
        # Should be valid BackboneMessage
        from omnimesh.messaging.omnimesh import BackboneMessage

        parsed = BackboneMessage.parse(decoded)
        assert isinstance(parsed, HeartbeatMessage)
        assert parsed._bridge_id == 1


class TestMeshcoreBackboneNodeBridgeMapping:
    """Tests for bridge ID to public key mapping."""

    @pytest.fixture
    def node(self):
        """Create a node for testing."""
        return MeshcoreBackboneNode()

    def test_register_bridge(self, node):
        """register_bridge should add mapping."""
        node.register_bridge(42, "pubkey123")

        assert node._bridge_id_to_pubkey[42] == "pubkey123"
        assert node._pubkey_to_bridge_id["pubkey123"] == 42

    def test_get_known_bridges(self, node):
        """get_known_bridges should return all mappings."""
        node.register_bridge(1, "pubkey1")
        node.register_bridge(2, "pubkey2")

        bridges = node.get_known_bridges()

        assert bridges == {1: "pubkey1", 2: "pubkey2"}

    def test_get_known_bridges_returns_copy(self, node):
        """get_known_bridges should return a copy."""
        node.register_bridge(1, "pubkey1")

        bridges = node.get_known_bridges()
        bridges[99] = "modified"

        assert 99 not in node._bridge_id_to_pubkey


class TestMeshcoreBackboneNodeAddressParser:
    """Tests for TCP address parsing."""

    @pytest.fixture
    def node(self):
        """Create a node for testing."""
        return MeshcoreBackboneNode()

    def test_parse_valid_tcp_address(self, node):
        """Valid TCP addresses should be parsed correctly."""
        host, port = node._parse_tcp_address("192.168.1.100:4403")
        assert host == "192.168.1.100"
        assert port == 4403

    def test_parse_tcp_address_with_hostname(self, node):
        """Hostnames should be parsed correctly."""
        host, port = node._parse_tcp_address("meshcore.local:8080")
        assert host == "meshcore.local"
        assert port == 8080

    def test_parse_tcp_address_ipv6(self, node):
        """IPv6 addresses should be parsed correctly."""
        host, port = node._parse_tcp_address("[::1]:4403")
        assert host == "::1"
        assert port == 4403

    def test_parse_invalid_tcp_address_no_port(self, node):
        """Address without port should raise ValueError."""
        with pytest.raises(ValueError, match="Invalid TCP address format"):
            node._parse_tcp_address("192.168.1.100")

    def test_parse_invalid_tcp_address_bad_port(self, node):
        """Address with invalid port should raise ValueError."""
        with pytest.raises(ValueError, match="Invalid port number"):
            node._parse_tcp_address("192.168.1.100:notaport")

    def test_parse_ipv6_without_brackets_rejected(self, node):
        """IPv6 addresses without brackets should be rejected as ambiguous."""
        with pytest.raises(ValueError, match="Ambiguous address format.*IPv6 addresses must use bracket notation"):
            node._parse_tcp_address("::1:4403")

    def test_parse_ipv6_malformed_brackets(self, node):
        """IPv6 addresses with malformed brackets should raise ValueError."""
        with pytest.raises(ValueError, match="Invalid IPv6 address format"):
            node._parse_tcp_address("[::1")

    def test_parse_ipv6_missing_port(self, node):
        """IPv6 addresses without port after brackets should raise ValueError."""
        with pytest.raises(ValueError, match="Invalid IPv6 address format"):
            node._parse_tcp_address("[::1]")

    def test_parse_ipv6_full_address(self, node):
        """Full IPv6 addresses should be parsed correctly."""
        host, port = node._parse_tcp_address("[2001:0db8:85a3:0000:0000:8a2e:0370:7334]:8080")
        assert host == "2001:0db8:85a3:0000:0000:8a2e:0370:7334"
        assert port == 8080


class TestMeshcoreConfigParser:
    """Tests for MeshcoreConfigParser."""

    def test_required_fields(self):
        """Config parser should have required fields defined."""
        parser = MeshcoreConfigParser()
        assert "connect_method" in parser._required_fields
        assert "address" in parser._required_fields
