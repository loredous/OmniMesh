import time
from typing import Any

from omnimesh.messaging.omnimesh import AccessLayerMessage


class MessageCache:

    def __init__(self, message_ttl_seconds: int = 300):
        self.cache = {}
        self._message_ttl_seconds = message_ttl_seconds

    def check(self, source_bridge: int, message: AccessLayerMessage):
        if message.message_id not in self.cache:
            self.cache[message.message_id] = {'source_bridge': source_bridge, 'message': message}
            return None
        else:
            return self.cache[message.message_id]
        
    def flush(self):
        current_time = time.time()
        keys_to_delete = [key for key, value in self.cache.items() if current_time - value['message'].rx_timestamp > self._message_ttl_seconds]
        for key in keys_to_delete:
            del self.cache[key]

class LocalNodeCache:

    def __init__(self, node_ttl_seconds: int = 600):
        self.local_nodes: dict[int, dict[str, Any]] = {}
        self._node_ttl_seconds = node_ttl_seconds

    def check(self, node_id: int):
        if node := self.local_nodes.get(node_id):
            node['last_seen'] = time.time()
        else:
            self.local_nodes[node_id] = {'last_seen': time.time()}
        return node

    def is_local(self, node_id: int) -> bool:
        """Check if a node is in the cache without updating last_seen timestamp.

        Args:
            node_id: The node ID to check

        Returns:
            True if the node is in the cache and has not expired, False otherwise.
        """
        node = self.local_nodes.get(node_id)
        if not node:
            return False

        last_seen = node.get('last_seen')
        if last_seen is None:
            # Defensive: treat entries without a valid timestamp as non-local
            del self.local_nodes[node_id]
            return False

        current_time = time.time()
        if current_time - last_seen > self._node_ttl_seconds:
            # Node has expired; remove it from the cache
            del self.local_nodes[node_id]
            return False

        return True
    def flush(self):
        current_time = time.time()
        keys_to_delete = [key for key, value in self.local_nodes.items() if current_time - value['last_seen'] > self._node_ttl_seconds]
        for key in keys_to_delete:
            del self.local_nodes[key]