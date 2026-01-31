"""Unit tests for MeshtasticAccessLayerMessage classification logic."""

import pytest

from omnimesh.messaging.omnimesh import MessageClassification
from omnimesh.nodes.meshtastic.message import (
    MeshtasticAccessLayerMessage,
    MESHTASTIC_BROADCAST_ADDR,
)


class TestMeshtasticAccessLayerMessageClassification:
    """Tests for MeshtasticAccessLayerMessage.classification property."""

    def test_text_message_broadcast_is_broadcast_classification(self):
        """Broadcast TEXT_MESSAGE_APP should be classified as BROADCAST."""
        msg = MeshtasticAccessLayerMessage(
            message_id=1,
            source_id=0x12345678,
            dest_id=MESHTASTIC_BROADCAST_ADDR,
            rx_timestamp=1000,
            message=b"Hello world",
            portnum="TEXT_MESSAGE_APP",
        )
        assert msg.classification == MessageClassification.BROADCAST

    def test_text_message_private_is_backbone_eligible(self):
        """Private TEXT_MESSAGE_APP should be classified as BACKBONE_ELIGIBLE."""
        msg = MeshtasticAccessLayerMessage(
            message_id=2,
            source_id=0x12345678,
            dest_id=0x87654321,
            rx_timestamp=1000,
            message=b"Private message",
            portnum="TEXT_MESSAGE_APP",
        )
        assert msg.classification == MessageClassification.BACKBONE_ELIGIBLE

    @pytest.mark.parametrize("portnum", [
        "ROUTING_APP",
        "NODEINFO_APP",
        "TRACEROUTE_APP",
        "ADMIN_APP",
        "REPLY_APP",
    ])
    def test_non_bridgeable_portnums_are_local_only(self, portnum: str):
        """Messages with non-bridgeable portnums should be classified as LOCAL_ONLY."""
        msg = MeshtasticAccessLayerMessage(
            message_id=3,
            source_id=0x12345678,
            dest_id=MESHTASTIC_BROADCAST_ADDR,
            rx_timestamp=1000,
            message=b"Test",
            portnum=portnum,
        )
        assert msg.classification == MessageClassification.LOCAL_ONLY

    def test_unknown_portnum_is_local_only(self):
        """Messages with unknown portnum should be classified as LOCAL_ONLY."""
        msg = MeshtasticAccessLayerMessage(
            message_id=4,
            source_id=0x12345678,
            dest_id=MESHTASTIC_BROADCAST_ADDR,
            rx_timestamp=1000,
            message=b"Test",
            portnum="UNKNOWN_APP",
        )
        assert msg.classification == MessageClassification.LOCAL_ONLY

    def test_position_app_is_local_only(self):
        """POSITION_APP should be LOCAL_ONLY (not bridgeable yet)."""
        msg = MeshtasticAccessLayerMessage(
            message_id=5,
            source_id=0x12345678,
            dest_id=MESHTASTIC_BROADCAST_ADDR,
            rx_timestamp=1000,
            message=b"Position data",
            portnum="POSITION_APP",
        )
        assert msg.classification == MessageClassification.LOCAL_ONLY

    def test_default_portnum_is_unknown(self):
        """Default portnum should be UNKNOWN."""
        msg = MeshtasticAccessLayerMessage(
            message_id=6,
            source_id=0x12345678,
            dest_id=MESHTASTIC_BROADCAST_ADDR,
            rx_timestamp=1000,
            message=b"Test",
        )
        assert msg.portnum == "UNKNOWN"
        assert msg.classification == MessageClassification.LOCAL_ONLY


class TestMeshtasticAccessLayerMessageStr:
    """Tests for MeshtasticAccessLayerMessage string representation."""

    def test_str_representation(self):
        """Test string representation includes all relevant fields."""
        msg = MeshtasticAccessLayerMessage(
            message_id=123,
            source_id=0xABCD1234,
            dest_id=0x5678EFAB,
            rx_timestamp=9999,
            message=b"Hello",
            portnum="TEXT_MESSAGE_APP",
        )
        s = str(msg)
        assert "MeshtasticAccessLayerMessage" in s
        assert "id=123" in s
        assert "src=2882343476" in s  # 0xABCD1234
        assert "dst=1450872747" in s  # 0x5678EFAB
        assert "portnum=TEXT_MESSAGE_APP" in s
        assert "len=5" in s


class TestMeshtasticAccessLayerMessageDataclass:
    """Tests for MeshtasticAccessLayerMessage dataclass behavior."""

    def test_inherits_from_access_layer_message(self):
        """MeshtasticAccessLayerMessage should inherit from AccessLayerMessage."""
        from omnimesh.messaging.omnimesh import AccessLayerMessage

        msg = MeshtasticAccessLayerMessage(
            message_id=1,
            source_id=100,
            dest_id=200,
            rx_timestamp=1000,
            message=b"test",
            portnum="TEXT_MESSAGE_APP",
        )
        assert isinstance(msg, AccessLayerMessage)

    def test_equality(self):
        """Two messages with same fields should be equal."""
        msg1 = MeshtasticAccessLayerMessage(
            message_id=1,
            source_id=100,
            dest_id=200,
            rx_timestamp=1000,
            message=b"test",
            portnum="TEXT_MESSAGE_APP",
        )
        msg2 = MeshtasticAccessLayerMessage(
            message_id=1,
            source_id=100,
            dest_id=200,
            rx_timestamp=1000,
            message=b"test",
            portnum="TEXT_MESSAGE_APP",
        )
        assert msg1 == msg2

    def test_inequality_different_portnum(self):
        """Messages with different portnums should not be equal."""
        msg1 = MeshtasticAccessLayerMessage(
            message_id=1,
            source_id=100,
            dest_id=200,
            rx_timestamp=1000,
            message=b"test",
            portnum="TEXT_MESSAGE_APP",
        )
        msg2 = MeshtasticAccessLayerMessage(
            message_id=1,
            source_id=100,
            dest_id=200,
            rx_timestamp=1000,
            message=b"test",
            portnum="ROUTING_APP",
        )
        assert msg1 != msg2
