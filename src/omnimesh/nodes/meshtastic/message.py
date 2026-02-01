from dataclasses import dataclass

from omnimesh.messaging.omnimesh import AccessLayerMessage, MessageClassification


# Meshtastic broadcast address (all 1s in 32 bits)
MESHTASTIC_BROADCAST_ADDR = 0xFFFFFFFF

# Meshtastic uses "^all" string for broadcast destination
MESHTASTIC_BROADCAST_STR = "^all"

# Portnums eligible for bridging to backbone
BRIDGEABLE_PORTNUMS = {
    "TEXT_MESSAGE_APP",
}


@dataclass
class MeshtasticAccessLayerMessage(AccessLayerMessage):
    """Meshtastic-specific AccessLayerMessage with portnum-aware classification.

    Attributes:
        portnum: The Meshtastic portnum string (e.g., "TEXT_MESSAGE_APP")
    """
    portnum: str = "UNKNOWN"

    @property
    def classification(self) -> MessageClassification:
        """Classify the message for routing decisions.

        Returns:
            LOCAL_ONLY: For any portnum not in BRIDGEABLE_PORTNUMS
            BROADCAST: For broadcast messages with bridgeable portnums
            BACKBONE_ELIGIBLE: For private/direct messages with bridgeable portnums
        """
        # Only portnums explicitly in BRIDGEABLE_PORTNUMS are eligible for backbone
        if self.portnum not in BRIDGEABLE_PORTNUMS:
            return MessageClassification.LOCAL_ONLY

        # For bridgeable messages, classify based on destination
        if self.dest_id == MESHTASTIC_BROADCAST_ADDR:
            return MessageClassification.BROADCAST

        # Private/direct message
        return MessageClassification.BACKBONE_ELIGIBLE

    def __repr__(self) -> str:
        return (
            f"MeshtasticAccessLayerMessage(message_id={self.message_id}, "
            f"source_id={self.source_id:#x}, dest_id={self.dest_id:#x}, "
            f"rx_timestamp={self.rx_timestamp}, portnum={self.portnum!r}, "
            f"message={self.message!r})"
        )

    def __str__(self) -> str:
        return (
            f"MeshtasticAccessLayerMessage(id={self.message_id}, src={self.source_id:#x}, "
            f"dst={self.dest_id:#x}, portnum={self.portnum}, len={len(self.message)})"
        )