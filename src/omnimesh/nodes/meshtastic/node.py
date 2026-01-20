

from omnimesh.config.config import ConfigParser, NodeConfigParser
from omnimesh.messaging.omnimesh import AccessLayerMessage
from omnimesh.nodes.node import AccessNode
import meshtastic


class MeshtasticConfigParser(NodeConfigParser):
    """Configuration parser for Meshtastic nodes"""
    _required_fields = {
        "connect_method": str,
        "address": str
    }

class MeshtasticAccessNode(AccessNode):
    """Meshtastic Access Layer Node implementation"""

    async def send_access_layer_message(self, message: AccessLayerMessage) -> None:
        """Send Access Layer Message to the mesh network

        Args:
            message (AccessLayerMessage): The message to send

        Returns:
            None
        """
        self._logger.debug(f"Sending ALM to mesh network: {message}")
        await self._meshtastic_interface.send_message(message)

ConfigParser.register_access_node_type("meshtastic", MeshtasticConfigParser)