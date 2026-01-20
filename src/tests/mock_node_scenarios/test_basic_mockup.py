import asyncio
import time
from omnimesh.bridge import OmnimeshBridge
from omnimesh.messaging.omnimesh import AccessLayerMessage
from omnimesh.nodes.mock.node import MockAccessNode, MockBackboneNode
from logging import basicConfig, DEBUG


def test_basic_mockup():
    basicConfig(level=DEBUG)
    test_bridge = OmnimeshBridge(bridge_id=1)
    access_node = MockAccessNode()
    access_node.set_mock_script(access_script)
    test_bridge.add_access_node(access_node)
    test_bridge.add_backbone_node(MockBackboneNode())
    asyncio.run(run_bridge(test_bridge))


access_script = {
    1: AccessLayerMessage(message_id=1, source_id=100, dest_id=200, rx_timestamp=int(time.time()), message=b"Access Message at t=1"),
    3: AccessLayerMessage(message_id=3, source_id=100, dest_id=200, rx_timestamp=int(time.time()), message=b"Access Message at t=3"),
    5: AccessLayerMessage(message_id=5, source_id=100, dest_id=200, rx_timestamp=int(time.time()), message=b"Access Message at t=5"),
}



async def run_bridge(test_bridge: OmnimeshBridge):
    
    await test_bridge.start()
    await asyncio.sleep(10)
    await test_bridge.stop()