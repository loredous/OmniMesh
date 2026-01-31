"""Unit tests for OmnimeshBridge message routing logic."""

from unittest.mock import MagicMock

import pytest

from omnimesh.bridge import OmnimeshBridge
from omnimesh.cache import LocalNodeCache
from omnimesh.messaging.omnimesh import (
    AccessLayerBackboneMessage,
    AccessLayerMessage,
    BackboneMessageType,
    MessageClassification,
)
from omnimesh.nodes.node import AccessNode, BackboneNode
from omnimesh.nodes.meshtastic.message import MESHTASTIC_BROADCAST_ADDR


class MockAccessNodeForBridge(AccessNode):
    """Mock AccessNode for bridge testing."""

    def initialize(self) -> None:
        self.sent_messages: list[AccessLayerMessage] = []

    async def _on_start(self) -> None:
        pass

    async def _on_stop(self) -> None:
        pass

    async def send_access_layer_message(self, message: AccessLayerMessage) -> None:
        self.sent_messages.append(message)


class MockBackboneNodeForBridge(BackboneNode):
    """Mock BackboneNode for bridge testing."""

    def initialize(self) -> None:
        self.sent_messages: list[tuple] = []

    async def _on_start(self) -> None:
        pass

    async def _on_stop(self) -> None:
        pass

    async def send_backbone_message(self, message, destination_node: int) -> None:
        self.sent_messages.append((message, destination_node))


class TestBridgeForwardingDecision:
    """Tests for _should_forward_to_backbone method."""

    @pytest.fixture
    def bridge(self):
        """Create a bridge for testing."""
        return OmnimeshBridge(bridge_id=1)

    def test_broadcast_message_always_forwarded(self, bridge):
        """Broadcast messages should always be forwarded."""
        message = AccessLayerMessage(
            message_id=1,
            source_id=0x12345678,
            dest_id=MESHTASTIC_BROADCAST_ADDR,
            rx_timestamp=1000,
            message=b"Hello broadcast",
        )
        assert bridge._should_forward_to_backbone(message) is True

    def test_private_message_to_unknown_node_forwarded(self, bridge):
        """Private messages to unknown nodes should be forwarded."""
        message = AccessLayerMessage(
            message_id=2,
            source_id=0x12345678,
            dest_id=0xABCD1234,  # Not in cache
            rx_timestamp=1000,
            message=b"Hello unknown",
        )
        assert bridge._should_forward_to_backbone(message) is True

    def test_private_message_to_local_node_not_forwarded(self, bridge):
        """Private messages to local nodes should NOT be forwarded."""
        # Add destination to local cache
        bridge._local_node_cache.check(0xABCD1234)

        message = AccessLayerMessage(
            message_id=3,
            source_id=0x12345678,
            dest_id=0xABCD1234,  # Now in cache
            rx_timestamp=1000,
            message=b"Hello local",
        )
        assert bridge._should_forward_to_backbone(message) is False


class TestBridgeLocalMessageHandling:
    """Tests for on_local_access_layer_message method."""

    @pytest.fixture
    def bridge_with_nodes(self):
        """Create a bridge with mock nodes."""
        bridge = OmnimeshBridge(bridge_id=1)
        access_node = MockAccessNodeForBridge()
        backbone_node = MockBackboneNodeForBridge()
        bridge.add_access_node(access_node)
        bridge.add_backbone_node(backbone_node)
        return bridge, access_node, backbone_node

    @pytest.mark.asyncio
    async def test_new_broadcast_message_forwarded_to_backbone(self, bridge_with_nodes):
        """New broadcast messages should be forwarded to backbone."""
        bridge, access_node, backbone_node = bridge_with_nodes

        message = AccessLayerMessage(
            message_id=1,
            source_id=0x12345678,
            dest_id=MESHTASTIC_BROADCAST_ADDR,
            rx_timestamp=1000,
            message=b"Broadcast",
        )

        await bridge.on_local_access_layer_message(message)

        assert len(backbone_node.sent_messages) == 1
        sent_msg, dest = backbone_node.sent_messages[0]
        assert isinstance(sent_msg, AccessLayerBackboneMessage)
        assert dest == 0  # Broadcast

    @pytest.mark.asyncio
    async def test_duplicate_message_not_forwarded(self, bridge_with_nodes):
        """Duplicate messages should not be forwarded."""
        bridge, access_node, backbone_node = bridge_with_nodes

        message = AccessLayerMessage(
            message_id=100,
            source_id=0x12345678,
            dest_id=MESHTASTIC_BROADCAST_ADDR,
            rx_timestamp=1000,
            message=b"Test",
        )

        # Send twice
        await bridge.on_local_access_layer_message(message)
        await bridge.on_local_access_layer_message(message)

        # Should only forward once
        assert len(backbone_node.sent_messages) == 1

    @pytest.mark.asyncio
    async def test_local_only_message_not_forwarded(self, bridge_with_nodes):
        """LOCAL_ONLY classified messages should not be forwarded."""
        bridge, access_node, backbone_node = bridge_with_nodes

        # Create a message that will be classified as LOCAL_ONLY
        message = MagicMock(spec=AccessLayerMessage)
        message.message_id = 200
        message.source_id = 0x12345678
        message.dest_id = MESHTASTIC_BROADCAST_ADDR
        message.rx_timestamp = 1000
        message.message = b"Test"
        message.classification = MessageClassification.LOCAL_ONLY

        await bridge.on_local_access_layer_message(message)

        assert len(backbone_node.sent_messages) == 0

    @pytest.mark.asyncio
    async def test_private_to_local_not_forwarded(self, bridge_with_nodes):
        """Private messages to local nodes should not be forwarded."""
        bridge, access_node, backbone_node = bridge_with_nodes

        # Mark destination as local
        bridge._local_node_cache.check(0xABCD1234)

        message = AccessLayerMessage(
            message_id=300,
            source_id=0x12345678,
            dest_id=0xABCD1234,
            rx_timestamp=1000,
            message=b"Private local",
        )

        await bridge.on_local_access_layer_message(message)

        assert len(backbone_node.sent_messages) == 0

    @pytest.mark.asyncio
    async def test_private_to_remote_forwarded(self, bridge_with_nodes):
        """Private messages to remote nodes should be forwarded."""
        bridge, access_node, backbone_node = bridge_with_nodes

        message = AccessLayerMessage(
            message_id=400,
            source_id=0x12345678,
            dest_id=0xDEADBEEF,  # Not in cache
            rx_timestamp=1000,
            message=b"Private remote",
        )

        await bridge.on_local_access_layer_message(message)

        assert len(backbone_node.sent_messages) == 1


class TestBridgeBackboneMessageHandling:
    """Tests for on_backbone_message method."""

    @pytest.fixture
    def bridge_with_nodes(self):
        """Create a bridge with mock nodes."""
        bridge = OmnimeshBridge(bridge_id=1)
        access_node = MockAccessNodeForBridge()
        backbone_node = MockBackboneNodeForBridge()
        bridge.add_access_node(access_node)
        bridge.add_backbone_node(backbone_node)
        return bridge, access_node, backbone_node

    @pytest.mark.asyncio
    async def test_access_layer_backbone_message_forwarded_to_access(self, bridge_with_nodes):
        """AccessLayerBackboneMessage should be forwarded to access nodes."""
        bridge, access_node, backbone_node = bridge_with_nodes

        # Create a backbone message
        backbone_msg = AccessLayerBackboneMessage()
        backbone_msg._message_type = BackboneMessageType.ACCESS_LAYER_MESSAGE
        backbone_msg._access_layer_source = 0x12345678
        backbone_msg._access_layer_destination = MESHTASTIC_BROADCAST_ADDR
        backbone_msg._source_bridge_id = 2  # Different bridge
        backbone_msg._timestamp = 1000
        backbone_msg._payload_data = b"From backbone"

        await bridge.on_backbone_message(backbone_msg)

        assert len(access_node.sent_messages) == 1
        sent_msg = access_node.sent_messages[0]
        assert sent_msg.source_id == 0x12345678
        assert sent_msg.dest_id == MESHTASTIC_BROADCAST_ADDR
        assert sent_msg.message == b"From backbone"

    @pytest.mark.asyncio
    async def test_duplicate_backbone_message_not_forwarded(self, bridge_with_nodes):
        """Duplicate backbone messages should not be forwarded."""
        bridge, access_node, backbone_node = bridge_with_nodes

        backbone_msg = AccessLayerBackboneMessage()
        backbone_msg._message_type = BackboneMessageType.ACCESS_LAYER_MESSAGE
        backbone_msg._access_layer_source = 0x12345678
        backbone_msg._access_layer_destination = MESHTASTIC_BROADCAST_ADDR
        backbone_msg._source_bridge_id = 2
        backbone_msg._timestamp = 1000
        backbone_msg._payload_data = b"Duplicate test"

        # Send twice
        await bridge.on_backbone_message(backbone_msg)
        await bridge.on_backbone_message(backbone_msg)

        # Should only forward once
        assert len(access_node.sent_messages) == 1

    @pytest.mark.asyncio
    async def test_non_access_layer_backbone_message_ignored(self, bridge_with_nodes):
        """Non-AccessLayerBackboneMessage should not be forwarded to access."""
        bridge, access_node, backbone_node = bridge_with_nodes

        # Create a different type of backbone message
        from omnimesh.messaging.omnimesh import HeartbeatMessage

        heartbeat = HeartbeatMessage()
        heartbeat._bridge_id = 2
        heartbeat._timestamp = 1000

        await bridge.on_backbone_message(heartbeat)

        # No messages forwarded to access
        assert len(access_node.sent_messages) == 0


class TestBridgeNodeManagement:
    """Tests for add_access_node and add_backbone_node methods."""

    def test_add_access_node_sets_handler_and_cache(self):
        """Adding access node should set message handler and local node cache."""
        bridge = OmnimeshBridge(bridge_id=1)
        access_node = MockAccessNodeForBridge()

        bridge.add_access_node(access_node)

        assert access_node._message_handler == bridge.on_local_access_layer_message
        assert access_node._local_node_cache == bridge._local_node_cache

    def test_add_backbone_node_sets_handler(self):
        """Adding backbone node should set message handler."""
        bridge = OmnimeshBridge(bridge_id=1)
        backbone_node = MockBackboneNodeForBridge()

        bridge.add_backbone_node(backbone_node)

        assert backbone_node._message_handler == bridge.on_backbone_message


class TestLocalNodeCacheIntegration:
    """Tests for LocalNodeCache integration."""

    def test_is_local_returns_false_for_unknown_node(self):
        """is_local should return False for nodes not in cache."""
        cache = LocalNodeCache()
        assert cache.is_local(0x12345678) is False

    def test_is_local_returns_true_after_check(self):
        """is_local should return True after check adds node."""
        cache = LocalNodeCache()
        cache.check(0x12345678)
        assert cache.is_local(0x12345678) is True

    def test_is_local_does_not_update_last_seen(self):
        """is_local should not update last_seen timestamp."""
        import time

        cache = LocalNodeCache()
        cache.check(0x12345678)
        original_time = cache.local_nodes[0x12345678]["last_seen"]

        # Wait a bit and check with is_local
        time.sleep(0.01)
        cache.is_local(0x12345678)

        # Time should not have changed
        assert cache.local_nodes[0x12345678]["last_seen"] == original_time

    def test_check_updates_last_seen(self):
        """check should update last_seen timestamp."""
        import time

        cache = LocalNodeCache()
        cache.check(0x12345678)
        original_time = cache.local_nodes[0x12345678]["last_seen"]

        # Wait a bit and check again
        time.sleep(0.01)
        cache.check(0x12345678)

        # Time should have changed
        assert cache.local_nodes[0x12345678]["last_seen"] > original_time
