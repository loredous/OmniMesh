from google.protobuf.internal import enum_type_wrapper as _enum_type_wrapper
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from typing import ClassVar as _ClassVar, Mapping as _Mapping, Optional as _Optional, Union as _Union

ACCESS_LAYER_MESSAGE: MessageType
BRIDGE_INFO: MessageType
CHANNEL: AccessLayerDestinationType
DESCRIPTOR: _descriptor.FileDescriptor
DIRECT: AccessLayerDestinationType
HEARTBEAT: MessageType
ROUTE_REQUEST: MessageType
ROUTE_RESPONSE: MessageType

class AccessLayerMessage(_message.Message):
    __slots__ = ["metadata", "payload", "source_bridge_id", "timestamp"]
    METADATA_FIELD_NUMBER: _ClassVar[int]
    PAYLOAD_FIELD_NUMBER: _ClassVar[int]
    SOURCE_BRIDGE_ID_FIELD_NUMBER: _ClassVar[int]
    TIMESTAMP_FIELD_NUMBER: _ClassVar[int]
    metadata: MessageMetadata
    payload: bytes
    source_bridge_id: int
    timestamp: int
    def __init__(self, metadata: _Optional[_Union[MessageMetadata, _Mapping]] = ..., source_bridge_id: _Optional[int] = ..., timestamp: _Optional[int] = ..., payload: _Optional[bytes] = ...) -> None: ...

class BackboneMessage(_message.Message):
    __slots__ = ["payload", "type"]
    PAYLOAD_FIELD_NUMBER: _ClassVar[int]
    TYPE_FIELD_NUMBER: _ClassVar[int]
    payload: bytes
    type: MessageType
    def __init__(self, type: _Optional[_Union[MessageType, str]] = ..., payload: _Optional[bytes] = ...) -> None: ...

class BridgeInfo(_message.Message):
    __slots__ = ["bridge_id", "description", "latitude", "longitude", "name"]
    BRIDGE_ID_FIELD_NUMBER: _ClassVar[int]
    DESCRIPTION_FIELD_NUMBER: _ClassVar[int]
    LATITUDE_FIELD_NUMBER: _ClassVar[int]
    LONGITUDE_FIELD_NUMBER: _ClassVar[int]
    NAME_FIELD_NUMBER: _ClassVar[int]
    bridge_id: int
    description: str
    latitude: float
    longitude: float
    name: str
    def __init__(self, bridge_id: _Optional[int] = ..., name: _Optional[str] = ..., description: _Optional[str] = ..., longitude: _Optional[float] = ..., latitude: _Optional[float] = ...) -> None: ...

class Heartbeat(_message.Message):
    __slots__ = ["bridge_id", "timestamp"]
    BRIDGE_ID_FIELD_NUMBER: _ClassVar[int]
    TIMESTAMP_FIELD_NUMBER: _ClassVar[int]
    bridge_id: int
    timestamp: int
    def __init__(self, bridge_id: _Optional[int] = ..., timestamp: _Optional[int] = ...) -> None: ...

class MessageMetadata(_message.Message):
    __slots__ = ["access_layer_destination", "access_layer_source"]
    ACCESS_LAYER_DESTINATION_FIELD_NUMBER: _ClassVar[int]
    ACCESS_LAYER_SOURCE_FIELD_NUMBER: _ClassVar[int]
    access_layer_destination: int
    access_layer_source: int
    def __init__(self, access_layer_source: _Optional[int] = ..., access_layer_destination: _Optional[int] = ...) -> None: ...

class RouteRequest(_message.Message):
    __slots__ = ["access_layer_destination_id", "request_id", "source_bridge_id"]
    ACCESS_LAYER_DESTINATION_ID_FIELD_NUMBER: _ClassVar[int]
    REQUEST_ID_FIELD_NUMBER: _ClassVar[int]
    SOURCE_BRIDGE_ID_FIELD_NUMBER: _ClassVar[int]
    access_layer_destination_id: int
    request_id: int
    source_bridge_id: int
    def __init__(self, request_id: _Optional[int] = ..., source_bridge_id: _Optional[int] = ..., access_layer_destination_id: _Optional[int] = ...) -> None: ...

class RouteResponse(_message.Message):
    __slots__ = ["last_seen", "request_id", "responding_bridge_id"]
    LAST_SEEN_FIELD_NUMBER: _ClassVar[int]
    REQUEST_ID_FIELD_NUMBER: _ClassVar[int]
    RESPONDING_BRIDGE_ID_FIELD_NUMBER: _ClassVar[int]
    last_seen: int
    request_id: int
    responding_bridge_id: int
    def __init__(self, request_id: _Optional[int] = ..., responding_bridge_id: _Optional[int] = ..., last_seen: _Optional[int] = ...) -> None: ...

class MessageType(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = []

class AccessLayerDestinationType(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = []
