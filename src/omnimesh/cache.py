"""Caching utilities for OmniMesh.

This module provides caches for message deduplication and local node tracking.
"""

import logging
import time
from typing import Any

from omnimesh.messaging.omnimesh import AccessLayerMessage

_logger = logging.getLogger(__name__)


class MessageCache:
    """Cache for message deduplication.

    Stores recently seen messages to detect and filter duplicates.
    Messages are automatically expired based on TTL.
    """

    def __init__(self, message_ttl_seconds: int = 300):
        """Initialize the message cache.

        Args:
            message_ttl_seconds: Time-to-live for cached messages in seconds
        """
        self.cache: dict[int, dict[str, Any]] = {}
        self._message_ttl_seconds = message_ttl_seconds
        _logger.debug(f"MessageCache initialized with TTL={message_ttl_seconds}s")

    def __repr__(self) -> str:
        return (
            f"MessageCache(message_ttl_seconds={self._message_ttl_seconds}, "
            f"cached_messages={len(self.cache)})"
        )

    def check(self, source_bridge: int, message: AccessLayerMessage) -> dict[str, Any] | None:
        """Check if a message is in the cache, adding it if not.

        Args:
            source_bridge: The bridge ID that sent the message
            message: The message to check

        Returns:
            None if the message is new (and was added to cache),
            or the cached entry if the message was already seen.
        """
        if message.message_id not in self.cache:
            self.cache[message.message_id] = {
                'source_bridge': source_bridge,
                'message': message
            }
            _logger.debug(
                f"Message {message.message_id} added to cache "
                f"(source_bridge={source_bridge}, cache_size={len(self.cache)})"
            )
            return None
        else:
            _logger.debug(f"Message {message.message_id} found in cache (duplicate)")
            return self.cache[message.message_id]

    def flush(self) -> None:
        """Remove expired messages from the cache."""
        current_time = time.time()
        keys_to_delete = [
            key for key, value in self.cache.items()
            if current_time - value['message'].rx_timestamp > self._message_ttl_seconds
        ]
        for key in keys_to_delete:
            del self.cache[key]
        if keys_to_delete:
            _logger.debug(f"Flushed {len(keys_to_delete)} expired messages from cache")


class LocalNodeCache:
    """Cache for tracking locally seen nodes.

    Stores node IDs that have been seen on the local mesh to determine
    if messages should be forwarded to the backbone or kept local.
    """

    def __init__(self, node_ttl_seconds: int = 600):
        """Initialize the local node cache.

        Args:
            node_ttl_seconds: Time-to-live for cached nodes in seconds
        """
        self.local_nodes: dict[int, dict[str, Any]] = {}
        self._node_ttl_seconds = node_ttl_seconds
        _logger.debug(f"LocalNodeCache initialized with TTL={node_ttl_seconds}s")

    def __repr__(self) -> str:
        return (
            f"LocalNodeCache(node_ttl_seconds={self._node_ttl_seconds}, "
            f"cached_nodes={len(self.local_nodes)})"
        )

    def check(self, node_id: int) -> dict[str, Any] | None:
        """Check if a node is in the cache, adding or updating it.

        Args:
            node_id: The node ID to check

        Returns:
            The existing node entry if found, or None if newly added.
        """
        if node := self.local_nodes.get(node_id):
            node['last_seen'] = time.time()
            _logger.debug(f"Node {node_id:#x} updated in local cache")
        else:
            self.local_nodes[node_id] = {'last_seen': time.time()}
            _logger.debug(
                f"Node {node_id:#x} added to local cache "
                f"(cache_size={len(self.local_nodes)})"
            )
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
            _logger.debug(f"Node {node_id:#x} not found in local cache")
            return False

        last_seen = node.get('last_seen')
        if last_seen is None:
            # Defensive: treat entries without a valid timestamp as non-local
            del self.local_nodes[node_id]
            _logger.debug(f"Node {node_id:#x} removed from cache (no timestamp)")
            return False

        current_time = time.time()
        if current_time - last_seen > self._node_ttl_seconds:
            # Node has expired; remove it from the cache
            del self.local_nodes[node_id]
            _logger.debug(f"Node {node_id:#x} expired and removed from cache")
            return False

        _logger.debug(f"Node {node_id:#x} is local (age={current_time - last_seen:.1f}s)")
        return True

    def flush(self) -> None:
        """Remove expired nodes from the cache."""
        current_time = time.time()
        keys_to_delete = [
            key for key, value in self.local_nodes.items()
            if current_time - value['last_seen'] > self._node_ttl_seconds
        ]
        for key in keys_to_delete:
            del self.local_nodes[key]
        if keys_to_delete:
            _logger.debug(f"Flushed {len(keys_to_delete)} expired nodes from cache")
