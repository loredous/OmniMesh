"""Integration tests for MeshcoreBackboneNode with OmnimeshBridge."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from omnimesh.bridge import OmnimeshBridge
from omnimesh.messaging.omnimesh import (
    AccessLayerBackboneMessage,
    AccessLayerMessage,
    BackboneMessageType,
    HeartbeatMessage,
)
from omnimesh.nodes.meshcore.node import MeshcoreBackboneNode
from omnimesh.nodes.mock.node import MockAccessNode


class TestMeshcoreBridgeIntegration:
    """Tests for MeshcoreBackboneNode integrated with OmnimeshBridge."""

    @pytest.fixture
    def mock_meshcore(self):
        """Create a mock MeshCore instance."""
        mock = MagicMock()
        mock.is_connected = True
        mock.subscribe = MagicMock(return_value="subscription_id")
        mock.unsubscribe = MagicMock()
        mock.start_auto_message_fetching = AsyncMock()
        mock.stop_auto_message_fetching = AsyncMock()
        mock.disconnect = AsyncMock()
        mock.commands = MagicMock()
        mock.commands.send_chan_msg = AsyncMock()
        mock.commands.send_msg = AsyncMock()
        return mock

    @pytest.fixture
    def bridge(self):
        """Create a bridge for testing."""
        return OmnimeshBridge(bridge_id=1)

    @pytest.fixture
    def access_node(self):
        """Create a mock access node for testing."""
        node = MockAccessNode()
        return node

    @pytest.fixture
    def meshcore_node(self):
        """Create a MeshcoreBackboneNode for testing."""
        return MeshcoreBackboneNode(
            connect_method="tcp",
            address="127.0.0.1:4403",
            channel="test_channel",
        )

    @pytest.mark.asyncio
    async def test_bridge_forwards_access_message_to_meshcore_backbone(
        self, bridge, access_node, meshcore_node, mock_meshcore
    ):
        """Access layer messages should be forwarded through meshcore backbone."""
        # Set up the bridge with nodes
        bridge.add_access_node(access_node)
        bridge.add_backbone_node(meshcore_node)

        # Inject the mock meshcore
        meshcore_node._meshcore = mock_meshcore

        # Create an access layer message (to unknown destination - should forward)
        message = AccessLayerMessage(
            message_id=1,
            source_id=0x12345678,
            dest_id=0xABCDEF00,  # Unknown, should forward to backbone
            rx_timestamp=1000,
            message=b"Test message",
        )

        # Simulate receiving from access layer
        await bridge.on_local_access_layer_message(message)

        # Verify the message was sent via meshcore channel broadcast
        mock_meshcore.commands.send_chan_msg.assert_called_once()
        call_kwargs = mock_meshcore.commands.send_chan_msg.call_args.kwargs
        assert call_kwargs["chan"] == "test_channel"
        assert "msg" in call_kwargs  # Base64 encoded message

    @pytest.mark.asyncio
    async def test_bridge_receives_backbone_message_from_meshcore(
        self, bridge, access_node, meshcore_node
    ):
        """Backbone messages received from meshcore should be forwarded to access layer."""
        # Set up the bridge with nodes
        bridge.add_access_node(access_node)
        bridge.add_backbone_node(meshcore_node)

        # Create a backbone message that would come from meshcore
        backbone_msg = AccessLayerBackboneMessage()
        backbone_msg._message_type = BackboneMessageType.ACCESS_LAYER_MESSAGE
        backbone_msg._access_layer_source = 0xABCDEF00
        backbone_msg._access_layer_destination = 0xFFFFFFFF  # Broadcast
        backbone_msg._source_bridge_id = 2  # Different bridge
        backbone_msg._timestamp = 1000
        backbone_msg._payload_data = b"From remote bridge"

        # Simulate receiving from backbone
        await bridge.on_backbone_message(backbone_msg)

        # Verify the access node received the message
        assert len(access_node.sent_messages) == 1
        sent_msg = access_node.sent_messages[0]
        assert sent_msg.source_id == 0xABCDEF00
        assert sent_msg.message == b"From remote bridge"

    @pytest.mark.asyncio
    async def test_bridge_lifecycle_with_meshcore_node(
        self, bridge, access_node, meshcore_node, mock_meshcore
    ):
        """Bridge should properly start and stop meshcore node."""
        bridge.add_access_node(access_node)
        bridge.add_backbone_node(meshcore_node)

        # Patch the MeshCore.create_tcp to return our mock
        with patch(
            "omnimesh.nodes.meshcore.node.MeshCore.create_tcp",
            new=AsyncMock(return_value=mock_meshcore),
        ):
            # Start the bridge
            await bridge.start()

            # Verify meshcore was started
            mock_meshcore.start_auto_message_fetching.assert_called_once()
            assert meshcore_node._meshcore == mock_meshcore

            # Stop the bridge
            await bridge.stop()

            # Verify meshcore was stopped
            mock_meshcore.stop_auto_message_fetching.assert_called_once()
            mock_meshcore.disconnect.assert_called_once()

    @pytest.mark.asyncio
    async def test_duplicate_backbone_messages_not_forwarded(
        self, bridge, access_node, meshcore_node
    ):
        """Duplicate backbone messages should be filtered by the bridge."""
        bridge.add_access_node(access_node)
        bridge.add_backbone_node(meshcore_node)

        # Create a backbone message
        backbone_msg = AccessLayerBackboneMessage()
        backbone_msg._message_type = BackboneMessageType.ACCESS_LAYER_MESSAGE
        backbone_msg._access_layer_source = 0x11111111
        backbone_msg._access_layer_destination = 0xFFFFFFFF
        backbone_msg._source_bridge_id = 3
        backbone_msg._timestamp = 2000
        backbone_msg._payload_data = b"Duplicate test"

        # Send the same message twice
        await bridge.on_backbone_message(backbone_msg)
        await bridge.on_backbone_message(backbone_msg)

        # Should only be forwarded once
        assert len(access_node.sent_messages) == 1

    @pytest.mark.asyncio
    async def test_heartbeat_message_not_forwarded_to_access(
        self, bridge, access_node, meshcore_node
    ):
        """Heartbeat messages should not be forwarded to access layer."""
        bridge.add_access_node(access_node)
        bridge.add_backbone_node(meshcore_node)

        # Create a heartbeat message
        heartbeat = HeartbeatMessage()
        heartbeat._bridge_id = 5
        heartbeat._timestamp = 3000

        # Send the heartbeat
        await bridge.on_backbone_message(heartbeat)

        # No messages should reach access layer
        assert len(access_node.sent_messages) == 0


class TestMeshcoreMessageHandlerIntegration:
    """Tests for message handler callback integration."""

    @pytest.fixture
    def meshcore_node(self):
        """Create a MeshcoreBackboneNode for testing."""
        return MeshcoreBackboneNode(
            connect_method="serial",
            address="/dev/ttyUSB0",
            channel="omnimesh",
        )

    @pytest.mark.asyncio
    async def test_message_handler_registered_by_bridge(self, meshcore_node):
        """Bridge should register its handler with the backbone node."""
        bridge = OmnimeshBridge(bridge_id=1)
        bridge.add_backbone_node(meshcore_node)

        assert meshcore_node._message_handler == bridge.on_backbone_message

    @pytest.mark.asyncio
    async def test_bridge_mapping_learned_from_heartbeat(self, meshcore_node):
        """Bridge ID to pubkey mapping should be learned from messages."""
        bridge = OmnimeshBridge(bridge_id=1)
        bridge.add_backbone_node(meshcore_node)

        # Create a heartbeat with bridge ID
        heartbeat = HeartbeatMessage()
        heartbeat._bridge_id = 42
        heartbeat._timestamp = 5000

        # Simulate the mapping update (as would happen in _process_meshcore_message)
        meshcore_node._update_bridge_mapping_from_message(
            heartbeat, "abc123def456pubkey"
        )

        # Verify mapping was learned
        known_bridges = meshcore_node.get_known_bridges()
        assert 42 in known_bridges
        assert known_bridges[42] == "abc123def456pubkey"
