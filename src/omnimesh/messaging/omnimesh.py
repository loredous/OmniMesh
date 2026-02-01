from dataclasses import dataclass
from enum import Enum
from typing import Any
from omnimesh.messaging import omnimesh_pb2

class MessageClassification(Enum):
    LOCAL_ONLY = 1
    BACKBONE_ELIGIBLE = 2
    BROADCAST = 3

# Broadcast address constant (all 1s in 32 bits)
BROADCAST_ADDRESS = 0xFFFFFFFF


@dataclass
class AccessLayerMessage:
    """Message from the access layer (local mesh network)."""

    message_id: int
    source_id: int
    dest_id: int
    rx_timestamp: int
    message: bytes

    @property
    def classification(self) -> MessageClassification:
        """Classify message based on destination.

        Returns BROADCAST if dest_id is the broadcast address,
        otherwise returns BACKBONE_ELIGIBLE.
        """
        if self.dest_id == BROADCAST_ADDRESS:
            return MessageClassification.BROADCAST
        return MessageClassification.BACKBONE_ELIGIBLE

    def __repr__(self) -> str:
        return (
            f"AccessLayerMessage(message_id={self.message_id}, "
            f"source_id={self.source_id:#x}, dest_id={self.dest_id:#x}, "
            f"rx_timestamp={self.rx_timestamp}, message={self.message!r})"
        )

    def __str__(self) -> str:
        return (
            f"AccessLayerMessage(id={self.message_id}, src={self.source_id:#x}, "
            f"dst={self.dest_id:#x}, ts={self.rx_timestamp}, len={len(self.message)})"
        )

class BackboneMessageType(Enum):
    HEARTBEAT = 0
    BRIDGE_INFO = 1
    ACCESS_LAYER_MESSAGE = 2
    ROUTE_REQUEST = 3
    ROUTE_RESPONSE = 4

class BackboneMessage:
    """Base class for backbone layer messages."""

    _message_type: BackboneMessageType | None = None
    _payload: bytes | None = None

    def __repr__(self) -> str:
        payload_len = len(self._payload) if self._payload else 0
        return (
            f"BackboneMessage(type={self._message_type}, payload_len={payload_len})"
        )

    def __str__(self) -> str:
        return f"BackboneMessage(type={self._message_type.name if self._message_type else 'None'})"

    @classmethod
    def parse(cls, data: bytes) -> 'BackboneMessage':
        # Implement deserialization logic here
        message = omnimesh_pb2.BackboneMessage.FromString(data)
        match message.type:
            case omnimesh_pb2.MessageType.HEARTBEAT:
                return HeartbeatMessage.parse(message.payload)
            case omnimesh_pb2.MessageType.BRIDGE_INFO:
                return BridgeInfoMessage.parse(message.payload)
            case omnimesh_pb2.MessageType.ACCESS_LAYER_MESSAGE:
                return AccessLayerBackboneMessage.parse(message.payload)
            case omnimesh_pb2.MessageType.ROUTE_REQUEST:
                return RouteRequestMessage.parse(message.payload)
            case omnimesh_pb2.MessageType.ROUTE_RESPONSE:
                return RouteResponseMessage.parse(message.payload)
            case _:
                pass
    def serialize(self) -> bytes:
        return omnimesh_pb2.BackboneMessage(
            type=self._message_type.value,
            payload=self._payload
        ).SerializeToString()

class HeartbeatMessage(BackboneMessage):
    """Heartbeat message for bridge liveness detection."""

    _message_type: BackboneMessageType = BackboneMessageType.HEARTBEAT
    _bridge_id: int
    _timestamp: int

    def __repr__(self) -> str:
        return f"HeartbeatMessage(bridge_id={self._bridge_id}, timestamp={self._timestamp})"

    def __str__(self) -> str:
        return f"HeartbeatMessage(bridge_id={self._bridge_id}, timestamp={self._timestamp})"

    @classmethod
    def parse(cls, data: bytes) -> 'HeartbeatMessage':
        message = omnimesh_pb2.Heartbeat.FromString(data)
        heartbeat = HeartbeatMessage()
        heartbeat._message_type = BackboneMessageType.HEARTBEAT
        heartbeat._payload = data
        heartbeat._bridge_id = message.bridge_id
        heartbeat._timestamp = message.timestamp
        return heartbeat
    
    def serialize(self) -> bytes:
        self._payload = omnimesh_pb2.Heartbeat(
            bridge_id=self._bridge_id,
            timestamp=self._timestamp
        ).SerializeToString()
        return super().serialize()
    
class BridgeInfoMessage(BackboneMessage):
    """Bridge information/advertisement message."""

    _message_type: BackboneMessageType = BackboneMessageType.BRIDGE_INFO
    _bridge_id: int
    _name: str
    _description: str
    _longitude: float
    _latitude: float

    def __repr__(self) -> str:
        return (
            f"BridgeInfoMessage(bridge_id={self._bridge_id}, name={self._name!r}, "
            f"description={self._description!r}, latitude={self._latitude}, "
            f"longitude={self._longitude})"
        )

    def __str__(self) -> str:
        return (
            f"BridgeInfoMessage(bridge_id={self._bridge_id}, name='{self._name}', "
            f"location=({self._latitude}, {self._longitude}))"
        )

    @classmethod
    def parse(cls, data: bytes) -> 'BridgeInfoMessage':
        message = omnimesh_pb2.BridgeInfo.FromString(data)
        bridge_info = BridgeInfoMessage()
        bridge_info._message_type = BackboneMessageType.BRIDGE_INFO
        bridge_info._payload = data
        bridge_info._bridge_id = message.bridge_id
        bridge_info._name = message.name
        bridge_info._description = message.description
        bridge_info._longitude = message.longitude
        bridge_info._latitude = message.latitude
        return bridge_info
    
    def serialize(self) -> bytes:
        self._payload = omnimesh_pb2.BridgeInfo(
            bridge_id=self._bridge_id,
            name=self._name,
            description=self._description,
            longitude=self._longitude,
            latitude=self._latitude
        ).SerializeToString()
        return super().serialize()

class AccessLayerBackboneMessage(BackboneMessage):
    """Access layer message wrapped for backbone transport."""

    _message_type: BackboneMessageType = BackboneMessageType.ACCESS_LAYER_MESSAGE
    _access_layer_source: int
    _access_layer_destination: int
    _source_bridge_id: int
    _timestamp: int
    _payload_data: bytes

    def __repr__(self) -> str:
        return (
            f"AccessLayerBackboneMessage(source={self._access_layer_source:#x}, "
            f"dest={self._access_layer_destination:#x}, bridge_id={self._source_bridge_id}, "
            f"timestamp={self._timestamp}, payload={self._payload_data!r})"
        )

    def __str__(self) -> str:
        return (
            f"AccessLayerBackboneMessage(src={self._access_layer_source:#x}, "
            f"dst={self._access_layer_destination:#x}, bridge={self._source_bridge_id}, "
            f"ts={self._timestamp}, len={len(self._payload_data)})"
        )

    @classmethod
    def parse(cls, data: bytes) -> 'AccessLayerBackboneMessage':
        message = omnimesh_pb2.AccessLayerMessage.FromString(data)
        access_layer = AccessLayerBackboneMessage()
        access_layer._message_type = BackboneMessageType.ACCESS_LAYER_MESSAGE
        access_layer._payload = data
        access_layer._access_layer_source = message.metadata.access_layer_source
        access_layer._access_layer_destination = message.metadata.access_layer_destination
        access_layer._source_bridge_id = message.source_bridge_id
        access_layer._timestamp = message.timestamp
        access_layer._payload_data = message.payload
        return access_layer
    
    def serialize(self) -> bytes:
        metadata = omnimesh_pb2.MessageMetadata(
            access_layer_source=self._access_layer_source,
            access_layer_destination=self._access_layer_destination
        )
        self._payload = omnimesh_pb2.AccessLayerMessage(
            metadata=metadata,
            source_bridge_id=self._source_bridge_id,
            timestamp=self._timestamp,
            payload=self._payload_data
        ).SerializeToString()
        return super().serialize()

    @classmethod
    def from_access_layer_message(cls, alm: AccessLayerMessage, source_bridge_id: int) -> 'AccessLayerBackboneMessage':
        access_layer = AccessLayerBackboneMessage()
        access_layer._message_type = BackboneMessageType.ACCESS_LAYER_MESSAGE
        access_layer._access_layer_source = alm.source_id
        access_layer._access_layer_destination = alm.dest_id
        access_layer._source_bridge_id = source_bridge_id
        access_layer._timestamp = alm.rx_timestamp
        access_layer._payload_data = alm.message 
        return access_layer

class RouteRequestMessage(BackboneMessage):
    """Request to find a route to an access layer destination."""

    _message_type: BackboneMessageType = BackboneMessageType.ROUTE_REQUEST
    _request_id: int
    _source_bridge_id: int
    _access_layer_destination_id: int

    def __repr__(self) -> str:
        return (
            f"RouteRequestMessage(request_id={self._request_id}, "
            f"source_bridge_id={self._source_bridge_id}, "
            f"access_layer_destination_id={self._access_layer_destination_id:#x})"
        )

    def __str__(self) -> str:
        return (
            f"RouteRequestMessage(request_id={self._request_id}, "
            f"src_bridge={self._source_bridge_id}, dst={self._access_layer_destination_id:#x})"
        )

    @classmethod
    def parse(cls, data: bytes) -> 'RouteRequestMessage':
        message = omnimesh_pb2.RouteRequest.FromString(data)
        route_request = RouteRequestMessage()
        route_request._message_type = BackboneMessageType.ROUTE_REQUEST
        route_request._payload = data
        route_request._request_id = message.request_id
        route_request._source_bridge_id = message.source_bridge_id
        route_request._access_layer_destination_id = message.access_layer_destination_id
        return route_request
    
    def serialize(self) -> bytes:
        self._payload = omnimesh_pb2.RouteRequest(
            request_id=self._request_id,
            source_bridge_id=self._source_bridge_id,
            access_layer_destination_id=self._access_layer_destination_id
        ).SerializeToString()
        return super().serialize()

class RouteResponseMessage(BackboneMessage):
    """Response to a route request."""

    _message_type: BackboneMessageType = BackboneMessageType.ROUTE_RESPONSE
    _request_id: int
    _responding_bridge_id: int
    _last_seen: int

    def __repr__(self) -> str:
        return (
            f"RouteResponseMessage(request_id={self._request_id}, "
            f"responding_bridge_id={self._responding_bridge_id}, last_seen={self._last_seen})"
        )

    def __str__(self) -> str:
        return (
            f"RouteResponseMessage(request_id={self._request_id}, "
            f"responding_bridge={self._responding_bridge_id}, last_seen={self._last_seen})"
        )

    @classmethod
    def parse(cls, data: bytes) -> 'RouteResponseMessage':
        message = omnimesh_pb2.RouteResponse.FromString(data)
        route_response = RouteResponseMessage()
        route_response._message_type = BackboneMessageType.ROUTE_RESPONSE
        route_response._payload = data
        route_response._request_id = message.request_id
        route_response._responding_bridge_id = message.responding_bridge_id
        route_response._last_seen = message.last_seen
        return route_response
    
    def serialize(self) -> bytes:
        self._payload = omnimesh_pb2.RouteResponse(
            request_id=self._request_id,
            responding_bridge_id=self._responding_bridge_id,
            last_seen=self._last_seen
        ).SerializeToString()
        return super().serialize()