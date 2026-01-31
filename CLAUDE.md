# CLAUDE.md - AI Assistant Guide for OmniMesh

## Project Overview

OmniMesh is a mesh network expansion system that bridges Meshtastic and Meshcore technologies to intelligently extend large-area mesh networks. It implements a three-layer architecture that connects distant Meshtastic mesh islands through a reliable backbone network.

**Version:** 0.1.0 (Early Development)
**License:** MIT
**Python:** 3.14+

## Architecture

### Three-Layer Design

```
┌─────────────────────────────────────────────────────────────┐
│                     ACCESS LAYER                            │
│  (Meshtastic nodes forming local mesh islands, 1-3 hops)    │
└─────────────────────────┬───────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────┐
│                     BRIDGE LAYER                            │
│  (Raspberry Pi devices with Meshtastic + Meshcore radios)   │
│  - OmnimeshBridge orchestrates message flow                 │
│  - AccessNode handles local mesh communication              │
│  - BackboneNode handles backbone communication              │
└─────────────────────────┬───────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────┐
│                    BACKBONE LAYER                           │
│  (Meshcore or IP network connecting bridge nodes)           │
└─────────────────────────────────────────────────────────────┘
```

### Key Components

- **OmnimeshBridge** (`src/omnimesh/bridge.py`): Core orchestrator that manages message flow between access and backbone layers. Uses message classification to determine forwarding decisions.
- **Node Abstractions** (`src/omnimesh/nodes/node.py`): Abstract base classes `Node`, `AccessNode`, `BackboneNode`
- **MeshtasticAccessNode** (`src/omnimesh/nodes/meshtastic/node.py`): Complete Meshtastic device integration via serial or TCP for access layer
- **MeshcoreBackboneNode** (`src/omnimesh/nodes/meshcore/node.py`): Complete Meshcore device integration via serial, TCP, or BLE for backbone layer
- **Message Protocol** (`src/omnimesh/messaging/`): Protocol Buffer-based serialization with classification system
- **Caching** (`src/omnimesh/cache.py`): `MessageCache` (duplicate suppression) and `LocalNodeCache` (node location tracking)

## Codebase Structure

```
/home/user/OmniMesh/
├── src/
│   ├── omnimesh/                    # Main package
│   │   ├── bridge.py               # OmnimeshBridge - core orchestration
│   │   ├── cache.py                # MessageCache, LocalNodeCache
│   │   ├── main.py                 # CLI entry point
│   │   ├── config/
│   │   │   └── config.py           # ConfigParser, NodeConfigParser (plugin system)
│   │   ├── messaging/
│   │   │   ├── omnimesh.py         # Message classes (AccessLayerMessage, BackboneMessage, etc.)
│   │   │   └── omnimesh_pb2.py     # Generated Protocol Buffer code
│   │   └── nodes/
│   │       ├── node.py             # Abstract base classes
│   │       ├── mock/
│   │       │   └── node.py         # MockAccessNode, MockBackboneNode for testing
│   │       ├── meshtastic/
│   │       │   ├── node.py         # MeshtasticAccessNode - access layer implementation
│   │       │   └── message.py      # MeshtasticAccessLayerMessage, constants, BRIDGEABLE_PORTNUMS
│   │       └── meshcore/
│   │           └── node.py         # MeshcoreBackboneNode - backbone layer implementation
│   └── tests/
│       ├── conftest.py             # Pytest configuration
│       ├── unit/                   # Unit tests
│       │   ├── test_bridge.py      # Bridge routing and forwarding tests
│       │   ├── test_meshtastic_node.py    # Meshtastic node lifecycle/receive/send tests
│       │   ├── test_meshtastic_message.py # Message classification tests
│       │   ├── test_meshcore_node.py      # Meshcore backbone node tests
│       │   └── test_messaging_omnimesh.py # Protocol buffer serialization tests
│       ├── integration/            # Integration tests for component interactions
│       │   └── test_meshcore_bridge_integration.py
│       └── mock_node_scenarios/    # End-to-end tests with mock nodes
│           └── test_basic_mockup.py
├── protobuf/
│   └── omnimesh.proto              # Protocol Buffer definitions
├── docs/
│   └── architecture.md             # Detailed architecture documentation
├── pyproject.toml                  # Project config (uv build system)
├── uv.lock                         # Locked dependencies
├── .python-version                 # Python 3.14
├── .devcontainer/
│   └── devcontainer.json           # Dev container setup
└── .vscode/
    └── settings.json               # pytest configuration
```

## Development Workflow

### Environment Setup

```bash
# Install uv package manager (if not using devcontainer)
pipx install uv

# Install dependencies
uv sync --dev

# Install protobuf compiler (for regenerating pb2 files)
sudo apt-get install protobuf-compiler
```

### Running the Application

```bash
# Run via entry point (after installation)
omnimesh

# Or run directly
python -m omnimesh.main
```

### Running Tests

```bash
# Run all tests
uv run pytest

# Run unit tests only
uv run pytest src/tests/unit/

# Run integration tests only
uv run pytest src/tests/integration/

# Run end-to-end tests with mock nodes
uv run pytest src/tests/mock_node_scenarios/

# Run with verbose output
uv run pytest -v
```

### Protocol Buffer Compilation

When modifying `protobuf/omnimesh.proto`, regenerate the Python code:

```bash
protoc --python_out=src/omnimesh/messaging/ protobuf/omnimesh.proto
```

## Code Conventions

### Async/Await Pattern

All node operations and bridge methods use Python's asyncio:

```python
async def on_local_access_layer_message(self, message: AccessLayerMessage) -> None:
    # Handle message asynchronously
    await self.send_ALBM_to_backbone(message)
```

### Sync-to-Async Bridging Pattern

When integrating with synchronous libraries (like meshtastic's pubsub), use this pattern:

```python
def _on_sync_callback(self, data: Any) -> None:
    """Sync callback from external library."""
    if self._event_loop is not None:
        asyncio.run_coroutine_threadsafe(
            self._on_async_handler(data),
            self._event_loop
        )

async def _on_async_handler(self, data: Any) -> None:
    """Async handler with actual processing logic."""
    # All processing happens here
    await self._message_handler(processed_data)
```

### Node Implementation Pattern

When creating new node types, extend the abstract base classes:

```python
class MyAccessNode(AccessNode):
    def initialize(self) -> None:
        # Called during __init__
        pass

    async def _on_start(self) -> None:
        # Called when node starts
        pass

    async def _on_stop(self) -> None:
        # Called when node stops
        pass

    async def send_access_layer_message(self, message: AccessLayerMessage) -> None:
        # Implement sending logic
        pass
```

### Message Handler Registration

Nodes register message handlers via the bridge:

```python
bridge = OmnimeshBridge(bridge_id=1)
bridge.add_access_node(access_node)  # Automatically sets handler and local_node_cache
bridge.add_backbone_node(backbone_node)
```

### Configuration Plugin System

Register new node types with the config parser:

```python
ConfigParser.register_access_node_type("my_type", MyNodeConfigParser())
ConfigParser.register_backbone_node_type("my_backbone_type", MyBackboneConfigParser())
```

### Constants and Shared Values

**Important:** Define constants in ONE canonical location and import them elsewhere. Avoid duplicating constants across files.

```python
# In message.py - canonical location for Meshtastic constants
MESHTASTIC_BROADCAST_ADDR = 0xFFFFFFFF
MESHTASTIC_BROADCAST_STR = "^all"
BRIDGEABLE_PORTNUMS = {"TEXT_MESSAGE_APP"}

# In other files - import, don't redefine
from omnimesh.nodes.meshtastic.message import MESHTASTIC_BROADCAST_ADDR
```

### Logging Convention

Use module-level loggers:

```python
self._logger = logging.getLogger(__name__)
self._logger.debug(f"Message received: {message}")
```

### Naming Conventions

- **Classes:** PascalCase (`OmnimeshBridge`, `AccessLayerMessage`)
- **Methods/Functions:** snake_case (`on_local_access_layer_message`)
- **Private members:** Prefix with underscore (`_message_cache`, `_running`)
- **Constants:** UPPER_SNAKE_CASE (`LOCAL_ONLY`, `BACKBONE_ELIGIBLE`)

## Message Classification System

Messages are classified for routing decisions. The bridge uses classification to determine forwarding:

| Classification | Description | Forwarding Behavior |
|---------------|-------------|---------------------|
| `LOCAL_ONLY` | Routing, nodeinfo, traceroute, admin messages | Never forwarded to backbone |
| `BACKBONE_ELIGIBLE` | Private/direct messages with bridgeable portnums | Forwarded only if destination NOT in local cache |
| `BROADCAST` | Broadcast messages with bridgeable portnums | Always forwarded (if not duplicate) |

### Classification Implementation

The base `AccessLayerMessage` classifies based on `dest_id`:
- `dest_id == 0xFFFFFFFF` → `BROADCAST`
- Otherwise → `BACKBONE_ELIGIBLE`

`MeshtasticAccessLayerMessage` overrides this with portnum-aware classification:
- Portnums NOT in `BRIDGEABLE_PORTNUMS` → `LOCAL_ONLY`
- Otherwise, uses destination-based classification

### Adding Bridgeable Portnums

To allow new message types to be bridged, add them to `BRIDGEABLE_PORTNUMS` in `src/omnimesh/nodes/meshtastic/message.py`:

```python
BRIDGEABLE_PORTNUMS = {
    "TEXT_MESSAGE_APP",
    "POSITION_APP",  # Add new portnums here
}
```

## Thread Safety Considerations

The `LocalNodeCache` is accessed from multiple threads:
- Meshtastic receive thread (via pubsub callbacks)
- Async event loop thread (via bridge operations)

When accessing shared state across threads, document the concurrency pattern:

```python
# NOTE: _local_node_cache is accessed from both this meshtastic receive thread
# and the async event loop thread (via the bridge, e.g. is_local()). Its
# implementation must therefore be safe for concurrent use.
if self._local_node_cache is not None:
    self._local_node_cache.check(from_id)
```

## Testing Patterns

### Unit Tests

Test serialization/deserialization round-trips:

```python
def test_heartbeat_message_serialization_deserialization():
    heartbeat = HeartbeatMessage()
    heartbeat._bridge_id = 42
    heartbeat._timestamp = 161803398

    serialized = heartbeat.serialize()
    parsed = BackboneMessage.parse(serialized)

    assert parsed._bridge_id == heartbeat._bridge_id
```

### Async Tests

Use `@pytest.mark.asyncio` for async test functions:

```python
@pytest.mark.asyncio
async def test_receive_text_message_calls_handler(self, node_with_handler):
    """Test async message handling."""
    packet = {"id": 12345, "fromId": "!abcd1234", ...}

    await node_with_handler._on_meshtastic_receive_async(packet)

    node_with_handler._message_handler.assert_called_once()
```

### Test Fixtures with Event Loops

For Python 3.14+, use `asyncio.new_event_loop()` instead of `get_event_loop()`:

```python
@pytest.fixture
def node_with_handler(self):
    with patch("omnimesh.nodes.meshtastic.node.pub"):
        node = MeshtasticAccessNode()
        node._message_handler = AsyncMock()
        node._event_loop = asyncio.new_event_loop()  # Not get_event_loop()
        node._local_node_cache = LocalNodeCache()
        return node
```

### Integration Tests with Mock Nodes

Use scriptable mock nodes for time-based message injection:

```python
mock_access = MockAccessNode()
mock_access.set_mock_script({
    0: access_message_1,   # Inject at t=0
    5: access_message_2,   # Inject at t=5s
})
bridge.add_access_node(mock_access)
await bridge.start()
```

## Key Dependencies

| Package | Purpose |
|---------|---------|
| `meshtastic>=2.7.6` | Meshtastic mesh network protocol |
| `meshcore>=2.2.5` | Meshcore backbone network protocol |
| `protobuf>=6.33.4` | Message serialization |
| `pypubsub>=4.0.3` | Meshtastic event handling |
| `pyyaml>=6.0.3` | Configuration file parsing |
| `pytest>=9.0.2` | Testing framework |
| `pytest-asyncio>=0.24.0` | Async test support |

## Important Files to Review

- `docs/architecture.md` - Detailed system design and packet flow diagrams
- `src/omnimesh/bridge.py` - Core bridge logic and forwarding decisions
- `src/omnimesh/nodes/node.py` - Node interface definitions
- `src/omnimesh/nodes/meshtastic/node.py` - Complete Meshtastic access node implementation
- `src/omnimesh/nodes/meshtastic/message.py` - Message classification implementation
- `src/omnimesh/nodes/meshcore/node.py` - Complete Meshcore backbone node implementation
- `src/omnimesh/messaging/omnimesh.py` - Message class implementations
- `protobuf/omnimesh.proto` - Protocol buffer schema

## Current Project Status

- ✅ Core bridge infrastructure implemented
- ✅ Protocol buffer messaging working
- ✅ Mock node testing framework in place
- ✅ Meshtastic access node integration complete (serial and TCP)
- ✅ Meshcore backbone node integration complete (serial, TCP, and BLE)
- ✅ Message routing with classification-based forwarding
- ✅ Comprehensive test coverage (98 tests: unit, integration, and end-to-end)
- ⬜ Configuration system scaffolded but not complete
- ⬜ End-to-end integration testing not yet done

## Common Tasks

### Adding a New Message Type

1. Add message definition to `protobuf/omnimesh.proto`
2. Regenerate `omnimesh_pb2.py` with protoc
3. Create message class in `src/omnimesh/messaging/omnimesh.py`
4. Add serialization/deserialization tests

### Adding a New Node Type

1. Create new module under `src/omnimesh/nodes/`
2. Extend `AccessNode` or `BackboneNode`
3. Implement required abstract methods:
   - `initialize()` - Called during `__init__`
   - `_on_start()` / `_on_stop()` - Lifecycle hooks
   - `send_access_layer_message()` or `send_backbone_message()`
4. If using sync callbacks, implement sync-to-async bridging pattern
5. Create corresponding `NodeConfigParser` if configurable
6. Register with `ConfigParser`
7. Add comprehensive tests (see `test_meshtastic_node.py` for example)

### Adding New Bridgeable Message Types

1. Add portnum string to `BRIDGEABLE_PORTNUMS` in `src/omnimesh/nodes/meshtastic/message.py`
2. Add tests for the new classification behavior
3. Update any documentation

### Debugging Tips

- Enable debug logging to see message flow
- Use mock nodes with scripts to simulate specific scenarios
- Check `_message_cache` for duplicate detection issues
- Verify Protocol Buffer serialization with unit tests
- For Meshtastic issues, check packet structure in `_on_meshtastic_receive_async`

## Pitfalls to Avoid

1. **Don't duplicate constants** - Define in one place, import elsewhere
2. **Don't filter messages in nodes** - Let the bridge handle classification-based decisions
3. **Don't use `asyncio.get_event_loop()`** in tests - Use `asyncio.new_event_loop()` for Python 3.14+
4. **Don't block in async methods** - Use sync-to-async bridging for sync callbacks
5. **Don't forget thread safety** - Document and handle concurrent access to shared state
