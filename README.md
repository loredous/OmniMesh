# OmniMesh

A flexible mesh network bridging system for intelligent expansion of large area networks.

## Overview

OmniMesh connects isolated mesh network islands through a backbone network, enabling long-range communication between distant networks while preserving local mesh behavior and minimizing unnecessary traffic. The system is designed with a plugin architecture that supports multiple access and backbone technologies.

### Architecture

OmniMesh uses a three-layer architecture:

```
┌─────────────────────────────────────────────────────────────┐
│                     ACCESS LAYER                            │
│  (Local mesh networks - Meshtastic, LoRa, etc.)             │
└─────────────────────────┬───────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────┐
│                     BRIDGE LAYER                            │
│  (OmniMesh bridge nodes)                                    │
│  - Routes eligible messages between layers                  │
│  - Tracks local vs remote nodes                             │
│  - Deduplicates messages                                    │
│  - Supports multiple access and backbone nodes              │
└─────────────────────────┬───────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────┐
│                    BACKBONE LAYER                           │
│  (Long-range network - Meshcore, IP, satellite, etc.)       │
└─────────────────────────────────────────────────────────────┘
```

**Key Concepts:**
- **Access Nodes**: Connect to local mesh networks and forward eligible messages to the backbone
- **Backbone Nodes**: Connect to the long-range backbone network linking bridge nodes together
- **Bridge**: Orchestrates message flow between access and backbone layers with intelligent routing

### Extensibility

OmniMesh uses a plugin system for node types. New access or backbone technologies can be added by implementing the `AccessNode` or `BackboneNode` abstract base classes and registering them with the configuration parser.

**Currently Supported:**

| Layer | Technology | Connection Methods |
|-------|------------|-------------------|
| Access | Meshtastic | Serial, TCP |
| Backbone | Meshcore | Serial, TCP, BLE |

Additional node types can be developed for other technologies such as LoRa, MQTT, IP networks, satellite links, or proprietary mesh protocols.

## Current Status

**Version:** 0.1.0 (MVP)

- [x] Core bridge infrastructure
- [x] Protocol buffer messaging
- [x] Plugin-based node type system
- [x] Message classification and routing
- [x] Duplicate message suppression
- [x] Local node tracking
- [x] YAML configuration system
- [x] CLI with config template generation
- [ ] Console node support for local testing
- [ ] Multi-bridge coordination
- [ ] Transparent retransmission of packets on the access layer

## Requirements

- Python 3.14+
- [uv](https://docs.astral.sh/uv/) package manager
- Hardware appropriate for your chosen access and backbone technologies

## Installation

### From Source

```bash
# Clone the repository
git clone https://github.com/loredous/OmniMesh.git
cd OmniMesh

# Install dependencies
uv sync

# Run OmniMesh
uv run omnimesh --help
```

## Configuration

OmniMesh uses YAML configuration files. Generate a template with all available node types:

```bash
uv run omnimesh --generate-config-template > config.yaml
```

### Example Configuration

```yaml
# Unique identifier for this bridge
bridge_id: 1

# Access layer nodes - connect to local mesh networks
access_nodes:
  - type: meshtastic
    connect_method: serial
    address: /dev/ttyUSB0

# Backbone layer nodes - connect to inter-bridge backbone
backbone_nodes:
  - type: meshcore
    connect_method: serial
    address: /dev/ttyUSB1
    channel: 0
```

### Available Node Types

Each node type has its own configuration options. Use `--generate-config-template` to see all available types and their options.

**Meshtastic Access Node:**
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `connect_method` | string | Yes | `serial` or `tcp` |
| `address` | string | Yes | Device path or IP address |

**Meshcore Backbone Node:**
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `connect_method` | string | Yes | `serial`, `tcp`, or `ble` |
| `address` | string | Yes | Device path, `host:port`, or MAC address |
| `ble_pin` | string | No | PIN for BLE pairing |
| `channel` | int | No | Channel number (0-255, default: 0) |

## Usage

```bash
# Run with a configuration file
uv run omnimesh -c config.yaml

# Run with verbose logging
uv run omnimesh -c config.yaml -v

```

## Development Setup

### Prerequisites

1. Install [uv](https://docs.astral.sh/uv/):
   ```bash
   # On Linux/macOS
   curl -LsSf https://astral.sh/uv/install.sh | sh

   # Or with pipx
   pipx install uv
   ```

2. Install protobuf compiler (for modifying protocol definitions):
   ```bash
   # Debian/Ubuntu
   sudo apt-get install protobuf-compiler

   # macOS
   brew install protobuf
   ```

### Setting Up the Development Environment

```bash
# Clone your fork
git clone https://github.com/YOUR_USERNAME/OmniMesh.git
cd OmniMesh

# Install all dependencies including dev/test
uv sync --all-extras

# Verify installation
uv run pytest
```

### Running Tests

```bash
# Run all tests
uv run pytest

# Run with verbose output
uv run pytest -v

# Run specific test categories
uv run pytest src/tests/unit/           # Unit tests only
uv run pytest src/tests/integration/    # Integration tests only
uv run pytest src/tests/mock_node_scenarios/  # End-to-end tests

# Run tests with coverage
uv run pytest --cov=omnimesh
```

### Adding New Node Types

To add support for a new access or backbone technology:

1. Create a new module under `src/omnimesh/nodes/`
2. Implement the `AccessNode` or `BackboneNode` abstract base class
3. Create a `NodeConfigParser` subclass for configuration
4. Register the node type with `ConfigParser.register_access_node_type()` or `ConfigParser.register_backbone_node_type()`
5. Add tests for the new node type

See `src/omnimesh/nodes/meshtastic/` or `src/omnimesh/nodes/meshcore/` for reference implementations.

### Regenerating Protocol Buffers

If you modify `protobuf/omnimesh.proto`:

```bash
protoc --python_out=src/omnimesh/messaging/ protobuf/omnimesh.proto
```

### Project Structure

```
OmniMesh/
├── src/
│   ├── omnimesh/
│   │   ├── bridge.py           # Core bridge orchestration
│   │   ├── cache.py            # Message and node caching
│   │   ├── main.py             # CLI entry point
│   │   ├── config/             # Configuration parsing
│   │   ├── messaging/          # Protocol buffer messages
│   │   └── nodes/              # Node implementations
│   │       ├── node.py         # Abstract base classes
│   │       ├── meshtastic/     # Meshtastic access node
│   │       ├── meshcore/       # Meshcore backbone node
│   │       └── mock/           # Mock nodes for testing
│   └── tests/
│       ├── unit/               # Unit tests
│       ├── integration/        # Integration tests
│       └── mock_node_scenarios/ # End-to-end tests
├── protobuf/                   # Protocol buffer definitions
├── docs/                       # Documentation
├── pyproject.toml              # Project configuration
└── CLAUDE.md                   # AI assistant guidelines
```

## Contributing

Contributions are welcome! Please follow these guidelines to ensure a smooth contribution process.

### Getting Started

1. **Fork the repository** on GitHub

2. **Clone your fork** locally:
   ```bash
   git clone https://github.com/YOUR_USERNAME/OmniMesh.git
   cd OmniMesh
   ```

3. **Add the upstream remote**:
   ```bash
   git remote add upstream https://github.com/loredous/OmniMesh.git
   ```

4. **Set up your development environment** (see [Development Setup](#development-setup))

### Making Changes

1. **Sync with upstream** before starting work:
   ```bash
   git fetch upstream
   git checkout main
   git merge upstream/main
   ```

2. **Create a feature branch**:
   ```bash
   git checkout -b feature/your-feature-name
   ```

   Use descriptive branch names:
   - `feature/add-lora-access-node` - New features
   - `fix/message-deduplication` - Bug fixes
   - `docs/update-readme` - Documentation
   - `refactor/node-lifecycle` - Code refactoring

3. **Make your changes**, following these guidelines:
   - Write clear, concise commit messages
   - Add tests for new functionality
   - Update documentation as needed
   - Follow existing code style and conventions

4. **Run tests** to ensure nothing is broken:
   ```bash
   uv run pytest
   ```

5. **Commit your changes**:
   ```bash
   git add .
   git commit -m "Add descriptive commit message"
   ```

### Submitting a Pull Request

1. **Push your branch** to your fork:
   ```bash
   git push origin feature/your-feature-name
   ```

2. **Open a Pull Request** on GitHub:
   - Go to the [OmniMesh repository](https://github.com/loredous/OmniMesh)
   - Click "New Pull Request"
   - Select "compare across forks"
   - Choose your fork and branch
   - Fill out the PR template with:
     - Summary of changes
     - Related issues (if any)
     - Test plan

3. **Address review feedback**:
   - Make requested changes in new commits
   - Push updates to your branch
   - The PR will update automatically

### Code Style

- Use type hints for function parameters and return values
- Follow PEP 8 naming conventions
- Add docstrings to public classes and methods
- Keep functions focused and concise
- Prefer editing existing files over creating new ones

### Reporting Issues

When reporting bugs, please include:
- Python version (`python --version`)
- OmniMesh version
- Operating system
- Steps to reproduce
- Expected vs actual behavior
- Relevant log output

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
