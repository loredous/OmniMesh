import omnimesh.messaging.omnimesh

def test_serialize_backbone_message():
    message = omnimesh.messaging.omnimesh.BackboneMessage()
    message._message_type = omnimesh.messaging.omnimesh.BackboneMessageType.HEARTBEAT
    message._payload = b"test payload"

    serialized = message.serialize()
    
    assert isinstance(serialized, bytes)

def test_parse_backbone_message():
    original_message = omnimesh.messaging.omnimesh.BackboneMessage()
    original_message._message_type = omnimesh.messaging.omnimesh.BackboneMessageType.HEARTBEAT
    original_message._payload = omnimesh.messaging.omnimesh_pb2.Heartbeat(
        bridge_id=1,
        timestamp=123456789
    ).SerializeToString()

    serialized = original_message.serialize()
    parsed_message = omnimesh.messaging.omnimesh.BackboneMessage.parse(serialized)

    assert parsed_message._message_type == original_message._message_type
    assert parsed_message._payload == original_message._payload

def test_heartbeat_message_serialization_deserialization():
    heartbeat = omnimesh.messaging.omnimesh.HeartbeatMessage()
    heartbeat._bridge_id = 42
    heartbeat._timestamp = 161803398

    serialized = heartbeat.serialize()
    parsed_heartbeat = omnimesh.messaging.omnimesh.BackboneMessage.parse(serialized)

    assert parsed_heartbeat._bridge_id == heartbeat._bridge_id
    assert parsed_heartbeat._timestamp == heartbeat._timestamp

def test_bridge_info_message_serialization_deserialization():
    bridge_info = omnimesh.messaging.omnimesh.BridgeInfoMessage()
    bridge_info._bridge_id = 7
    bridge_info._name = "Test Bridge"
    bridge_info._description = "A test bridge for unit testing"
    bridge_info._longitude = -122.4194
    bridge_info._latitude = 37.7749

    serialized = bridge_info.serialize()
    parsed_bridge_info = omnimesh.messaging.omnimesh.BackboneMessage.parse(serialized)

    assert parsed_bridge_info._bridge_id == bridge_info._bridge_id
    assert parsed_bridge_info._name == bridge_info._name
    assert parsed_bridge_info._description == bridge_info._description
    assert round(parsed_bridge_info._longitude,3) == round(bridge_info._longitude,3)
    assert round(parsed_bridge_info._latitude,3) == round(bridge_info._latitude,3)

def test_access_layer_backbone_message_serialization_deserialization():
    access_layer = omnimesh.messaging.omnimesh.AccessLayerBackboneMessage()
    access_layer._access_layer_source = 100
    access_layer._access_layer_destination = 200
    access_layer._source_bridge_id = 5
    access_layer._timestamp = 987654321
    access_layer._payload_data = b"test access layer payload"

    serialized = access_layer.serialize()
    parsed_access_layer = omnimesh.messaging.omnimesh.BackboneMessage.parse(serialized)

    assert parsed_access_layer._access_layer_source == access_layer._access_layer_source
    assert parsed_access_layer._access_layer_destination == access_layer._access_layer_destination
    assert parsed_access_layer._source_bridge_id == access_layer._source_bridge_id
    assert parsed_access_layer._timestamp == access_layer._timestamp
    assert parsed_access_layer._payload_data == access_layer._payload_data

def test_route_request_message_serialization_deserialization():
    route_request = omnimesh.messaging.omnimesh.RouteRequestMessage()
    route_request._request_id = 12345
    route_request._source_bridge_id = 3
    route_request._access_layer_destination_id = 999

    serialized = route_request.serialize()
    parsed_route_request = omnimesh.messaging.omnimesh.BackboneMessage.parse(serialized)

    assert parsed_route_request._request_id == route_request._request_id
    assert parsed_route_request._source_bridge_id == route_request._source_bridge_id
    assert parsed_route_request._access_layer_destination_id == route_request._access_layer_destination_id

def test_route_response_message_serialization_deserialization():
    route_response = omnimesh.messaging.omnimesh.RouteResponseMessage()
    route_response._request_id = 12345
    route_response._responding_bridge_id = 8
    route_response._last_seen = 1234567890

    serialized = route_response.serialize()
    parsed_route_response = omnimesh.messaging.omnimesh.BackboneMessage.parse(serialized)

    assert parsed_route_response._request_id == route_response._request_id
    assert parsed_route_response._responding_bridge_id == route_response._responding_bridge_id
    assert parsed_route_response._last_seen == route_response._last_seen