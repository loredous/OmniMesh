from omnimesh.messaging.omnimesh import AccessLayerMessage, MessageClassification


class MeshtasticAccessLayerMessage(AccessLayerMessage):
    
    @property
    def classification(self) -> MessageClassification:
        # Implement actual classification logic based on Meshtastic protocol
        return MessageClassification.BACKBONE_ELIGIBLE