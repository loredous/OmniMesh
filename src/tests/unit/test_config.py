"""Tests for the configuration parsing system."""

import pytest

from omnimesh.config.config import (
    ConfigParser,
    FieldSpec,
    NodeConfigParser,
)

# Import node modules to trigger registration of their config parsers.
# These imports have side effects (calling ConfigParser.register_*_node_type)
# and must be kept even though the modules are not directly referenced.
import omnimesh.nodes.console.node  # noqa: F401
import omnimesh.nodes.meshtastic.node  # noqa: F401
import omnimesh.nodes.meshcore.node  # noqa: F401


class TestFieldSpec:
    """Test the FieldSpec dataclass."""

    def test_field_spec_creation(self):
        """Test creating a FieldSpec."""
        spec = FieldSpec(
            field_type=str,
            description="Test field",
            default="default_value",
            example="example_value",
        )
        assert spec.field_type == str
        assert spec.description == "Test field"
        assert spec.default == "default_value"
        assert spec.example == "example_value"

    def test_field_spec_defaults(self):
        """Test FieldSpec default values."""
        spec = FieldSpec(field_type=int, description="Test")
        assert spec.default is None
        assert spec.example is None


class TestNodeConfigParser:
    """Test the NodeConfigParser base class."""

    def test_validate_missing_required_field(self):
        """Test validation fails for missing required field."""

        class TestParser(NodeConfigParser):
            _required_fields = {
                "required_field": FieldSpec(str, "A required field"),
            }

            def create_node(self):
                return None

        parser = TestParser()
        parser.parse({})
        errors = parser.validate_config()

        assert len(errors) == 1
        assert "Missing required field: required_field" in str(errors[0])

    def test_validate_wrong_type_required_field(self):
        """Test validation fails for wrong type in required field."""

        class TestParser(NodeConfigParser):
            _required_fields = {
                "int_field": FieldSpec(int, "An integer field"),
            }

            def create_node(self):
                return None

        parser = TestParser()
        parser.parse({"int_field": "not an int"})
        errors = parser.validate_config()

        assert len(errors) == 1
        assert "Incorrect type" in str(errors[0])
        assert "int_field" in str(errors[0])

    def test_validate_wrong_type_optional_field(self):
        """Test validation fails for wrong type in optional field."""

        class TestParser(NodeConfigParser):
            _optional_fields = {
                "opt_field": FieldSpec(str, "An optional string field"),
            }

            def create_node(self):
                return None

        parser = TestParser()
        parser.parse({"opt_field": 123})
        errors = parser.validate_config()

        assert len(errors) == 1
        assert "Incorrect type" in str(errors[0])

    def test_validate_none_optional_field_passes(self):
        """Test validation passes when optional field is None."""

        class TestParser(NodeConfigParser):
            _optional_fields = {
                "opt_field": FieldSpec(str, "An optional field"),
            }

            def create_node(self):
                return None

        parser = TestParser()
        parser.parse({"opt_field": None})
        errors = parser.validate_config()

        assert len(errors) == 0

    def test_validate_valid_config(self):
        """Test validation passes for valid config."""

        class TestParser(NodeConfigParser):
            _required_fields = {
                "name": FieldSpec(str, "Name field"),
            }
            _optional_fields = {
                "count": FieldSpec(int, "Count field"),
            }

            def create_node(self):
                return None

        parser = TestParser()
        parser.parse({"name": "test", "count": 5})
        errors = parser.validate_config()

        assert len(errors) == 0

    def test_get_config_value(self):
        """Test getting config values with defaults."""

        class TestParser(NodeConfigParser):
            def create_node(self):
                return None

        parser = TestParser()
        parser.parse({"existing": "value"})

        assert parser.get_config_value("existing") == "value"
        assert parser.get_config_value("missing") is None
        assert parser.get_config_value("missing", "default") == "default"

    def test_generate_template_entry(self):
        """Test template entry generation."""

        class TestParser(NodeConfigParser):
            _required_fields = {
                "required_str": FieldSpec(str, "Required string", example="example"),
                "required_int": FieldSpec(int, "Required int"),
            }
            _optional_fields = {
                "opt_str": FieldSpec(str, "Optional string", default="opt_default"),
            }

            def create_node(self):
                return None

        template = TestParser.generate_template_entry()

        assert template["required_str"] == "example"
        assert template["required_int"] == 0
        assert template["opt_str"] == "opt_default"

    def test_get_field_comments(self):
        """Test field comment generation."""

        class TestParser(NodeConfigParser):
            _required_fields = {
                "name": FieldSpec(str, "The name"),
            }
            _optional_fields = {
                "count": FieldSpec(int, "The count", default=10),
            }

            def create_node(self):
                return None

        comments = TestParser.get_field_comments()

        assert any("Required fields:" in c for c in comments)
        assert any("name (str): The name" in c for c in comments)
        assert any("Optional fields:" in c for c in comments)
        assert any("count (int): The count, default: 10" in c for c in comments)


class TestConfigParser:
    """Test the main ConfigParser class."""

    @pytest.fixture
    def config_file(self, tmp_path):
        """Create a temporary config file."""

        def _create_config(content: str) -> str:
            config_path = tmp_path / "config.yaml"
            config_path.write_text(content)
            return str(config_path)

        return _create_config

    def test_parse_valid_config(self, config_file):
        """Test parsing a valid configuration file."""
        content = """
bridge_id: 42
access_nodes:
  - type: meshtastic
    connect_method: serial
    address: /dev/ttyUSB0
backbone_nodes:
  - type: meshcore
    connect_method: tcp
    address: 192.168.1.100:4403
"""
        path = config_file(content)
        parser = ConfigParser()
        errors = parser.parse(path)

        assert len(errors) == 0
        config = parser.get_parsed_config()
        assert config.bridge_id == 42
        assert len(config.access_nodes) == 1
        assert len(config.backbone_nodes) == 1

    def test_parse_missing_bridge_id(self, config_file):
        """Test parsing config without bridge_id."""
        content = """
access_nodes: []
backbone_nodes: []
"""
        path = config_file(content)
        parser = ConfigParser()
        errors = parser.parse(path)

        assert len(errors) == 1
        assert "bridge_id" in str(errors[0])

    def test_parse_invalid_bridge_id_type(self, config_file):
        """Test parsing config with wrong bridge_id type."""
        content = """
bridge_id: "not_an_int"
access_nodes: []
"""
        path = config_file(content)
        parser = ConfigParser()
        errors = parser.parse(path)

        assert len(errors) == 1
        assert "bridge_id must be an integer" in str(errors[0])

    def test_parse_file_not_found(self):
        """Test parsing non-existent file."""
        parser = ConfigParser()
        errors = parser.parse("/nonexistent/path/config.yaml")

        assert len(errors) == 1
        assert "not found" in str(errors[0])

    def test_parse_empty_file(self, config_file):
        """Test parsing empty config file."""
        path = config_file("")
        parser = ConfigParser()
        errors = parser.parse(path)

        assert len(errors) == 1
        assert "empty" in str(errors[0])

    def test_parse_unknown_node_type(self, config_file):
        """Test parsing config with unknown node type."""
        content = """
bridge_id: 1
access_nodes:
  - type: unknown_type
    some_field: value
"""
        path = config_file(content)
        parser = ConfigParser()
        errors = parser.parse(path)

        assert len(errors) == 1
        assert "unknown access node type 'unknown_type'" in str(errors[0])

    def test_parse_node_missing_type(self, config_file):
        """Test parsing config with node missing type field."""
        content = """
bridge_id: 1
access_nodes:
  - connect_method: serial
    address: /dev/ttyUSB0
"""
        path = config_file(content)
        parser = ConfigParser()
        errors = parser.parse(path)

        assert len(errors) == 1
        assert "missing required field 'type'" in str(errors[0])

    def test_parse_node_validation_error(self, config_file):
        """Test parsing config with node validation errors."""
        content = """
bridge_id: 1
access_nodes:
  - type: meshtastic
    connect_method: invalid_method
    address: /dev/ttyUSB0
"""
        path = config_file(content)
        parser = ConfigParser()
        errors = parser.parse(path)

        assert len(errors) == 1
        assert "connect_method" in str(errors[0])

    def test_parse_missing_required_node_field(self, config_file):
        """Test parsing config with missing required node field."""
        content = """
bridge_id: 1
access_nodes:
  - type: meshtastic
    connect_method: serial
    # address is missing
"""
        path = config_file(content)
        parser = ConfigParser()
        errors = parser.parse(path)

        assert len(errors) == 1
        assert "address" in str(errors[0])

    def test_parse_with_optional_fields(self, config_file):
        """Test parsing config with optional fields."""
        content = """
bridge_id: 1
access_nodes: []
backbone_nodes:
  - type: meshcore
    connect_method: ble
    address: AA:BB:CC:DD:EE:FF
    ble_pin: "123456"
    channel: 5
"""
        path = config_file(content)
        parser = ConfigParser()
        errors = parser.parse(path)

        assert len(errors) == 0
        config = parser.get_parsed_config()
        assert len(config.backbone_nodes) == 1

    def test_create_bridge(self, config_file):
        """Test creating a bridge from parsed config."""
        content = """
bridge_id: 99
access_nodes: []
backbone_nodes: []
"""
        path = config_file(content)
        parser = ConfigParser()
        errors = parser.parse(path)
        assert len(errors) == 0

        bridge = parser.create_bridge()
        assert bridge.bridge_id == 99

    def test_create_bridge_without_parse_raises(self):
        """Test that create_bridge raises if parse wasn't called."""
        parser = ConfigParser()
        with pytest.raises(RuntimeError, match="has not been parsed"):
            parser.create_bridge()

    def test_generate_template(self):
        """Test template generation includes registered node types."""
        template = ConfigParser.generate_template()

        assert "bridge_id:" in template
        assert "access_nodes:" in template
        assert "backbone_nodes:" in template
        assert "meshtastic" in template
        assert "meshcore" in template
        assert "connect_method" in template
        assert "address" in template


class TestMeshtasticConfigParser:
    """Test the Meshtastic node config parser."""

    def test_valid_serial_config(self):
        """Test valid serial configuration."""
        from omnimesh.nodes.meshtastic.node import MeshtasticConfigParser

        parser = MeshtasticConfigParser()
        parser.parse({
            "type": "meshtastic",
            "connect_method": "serial",
            "address": "/dev/ttyUSB0",
        })
        errors = parser.validate_config()

        assert len(errors) == 0

    def test_valid_tcp_config(self):
        """Test valid TCP configuration."""
        from omnimesh.nodes.meshtastic.node import MeshtasticConfigParser

        parser = MeshtasticConfigParser()
        parser.parse({
            "type": "meshtastic",
            "connect_method": "tcp",
            "address": "192.168.1.100",
        })
        errors = parser.validate_config()

        assert len(errors) == 0

    def test_invalid_connect_method(self):
        """Test invalid connect_method."""
        from omnimesh.nodes.meshtastic.node import MeshtasticConfigParser

        parser = MeshtasticConfigParser()
        parser.parse({
            "type": "meshtastic",
            "connect_method": "bluetooth",
            "address": "AA:BB:CC:DD:EE:FF",
        })
        errors = parser.validate_config()

        assert len(errors) == 1
        assert "serial" in str(errors[0]) or "tcp" in str(errors[0])

    def test_create_node(self):
        """Test creating a node from config."""
        from omnimesh.nodes.meshtastic.node import MeshtasticConfigParser, MeshtasticAccessNode

        parser = MeshtasticConfigParser()
        parser.parse({
            "type": "meshtastic",
            "connect_method": "serial",
            "address": "/dev/ttyACM0",
        })

        node = parser.create_node()
        assert isinstance(node, MeshtasticAccessNode)
        assert node._connect_method == "serial"
        assert node._address == "/dev/ttyACM0"


class TestMeshcoreConfigParser:
    """Test the Meshcore node config parser."""

    def test_valid_serial_config(self):
        """Test valid serial configuration."""
        from omnimesh.nodes.meshcore.node import MeshcoreConfigParser

        parser = MeshcoreConfigParser()
        parser.parse({
            "type": "meshcore",
            "connect_method": "serial",
            "address": "/dev/ttyUSB1",
        })
        errors = parser.validate_config()

        assert len(errors) == 0

    def test_valid_tcp_config(self):
        """Test valid TCP configuration."""
        from omnimesh.nodes.meshcore.node import MeshcoreConfigParser

        parser = MeshcoreConfigParser()
        parser.parse({
            "type": "meshcore",
            "connect_method": "tcp",
            "address": "192.168.1.100:4403",
        })
        errors = parser.validate_config()

        assert len(errors) == 0

    def test_valid_ble_config(self):
        """Test valid BLE configuration."""
        from omnimesh.nodes.meshcore.node import MeshcoreConfigParser

        parser = MeshcoreConfigParser()
        parser.parse({
            "type": "meshcore",
            "connect_method": "ble",
            "address": "AA:BB:CC:DD:EE:FF",
            "ble_pin": "123456",
        })
        errors = parser.validate_config()

        assert len(errors) == 0

    def test_invalid_connect_method(self):
        """Test invalid connect_method."""
        from omnimesh.nodes.meshcore.node import MeshcoreConfigParser

        parser = MeshcoreConfigParser()
        parser.parse({
            "type": "meshcore",
            "connect_method": "wifi",
            "address": "192.168.1.100",
        })
        errors = parser.validate_config()

        assert len(errors) == 1
        assert "serial" in str(errors[0]) or "tcp" in str(errors[0]) or "ble" in str(errors[0])

    def test_create_node_with_defaults(self):
        """Test creating a node uses default channel."""
        from omnimesh.nodes.meshcore.node import MeshcoreConfigParser, MeshcoreBackboneNode

        parser = MeshcoreConfigParser()
        parser.parse({
            "type": "meshcore",
            "connect_method": "serial",
            "address": "/dev/ttyUSB1",
        })

        node = parser.create_node()
        assert isinstance(node, MeshcoreBackboneNode)
        assert node._connect_method == "serial"
        assert node._address == "/dev/ttyUSB1"
        assert node._channel == 0

    def test_create_node_with_custom_channel(self):
        """Test creating a node with custom channel."""
        from omnimesh.nodes.meshcore.node import MeshcoreConfigParser, MeshcoreBackboneNode

        parser = MeshcoreConfigParser()
        parser.parse({
            "type": "meshcore",
            "connect_method": "tcp",
            "address": "192.168.1.100:4403",
            "channel": 10,
        })

        node = parser.create_node()
        assert node._channel == 10


class TestSingletonNodeValidation:
    """Test validation for singleton node types (e.g., console nodes)."""

    @pytest.fixture
    def config_file(self, tmp_path):
        """Create a temporary config file with given content."""
        def _create(content: str) -> str:
            file_path = tmp_path / "config.yaml"
            file_path.write_text(content)
            return str(file_path)
        return _create

    def test_single_console_access_node_allowed(self, config_file):
        """Test that a single console access node is allowed."""
        content = """
bridge_id: 1
access_nodes:
  - type: console
backbone_nodes: []
"""
        path = config_file(content)
        parser = ConfigParser()
        errors = parser.parse(path)

        assert len(errors) == 0

    def test_multiple_console_access_nodes_rejected(self, config_file):
        """Test that multiple console access nodes are rejected."""
        content = """
bridge_id: 1
access_nodes:
  - type: console
    node_id: 0x1234
  - type: console
    node_id: 0x5678
backbone_nodes: []
"""
        path = config_file(content)
        parser = ConfigParser()
        errors = parser.parse(path)

        assert len(errors) == 1
        assert "Only one 'console' access node" in str(errors[0])
        assert "found 2" in str(errors[0])

    def test_single_console_backbone_node_allowed(self, config_file):
        """Test that a single console backbone node is allowed."""
        content = """
bridge_id: 1
access_nodes: []
backbone_nodes:
  - type: console
"""
        path = config_file(content)
        parser = ConfigParser()
        errors = parser.parse(path)

        assert len(errors) == 0

    def test_multiple_console_backbone_nodes_rejected(self, config_file):
        """Test that multiple console backbone nodes are rejected."""
        content = """
bridge_id: 1
access_nodes: []
backbone_nodes:
  - type: console
    bridge_id: 1
  - type: console
    bridge_id: 2
"""
        path = config_file(content)
        parser = ConfigParser()
        errors = parser.parse(path)

        assert len(errors) == 1
        assert "Only one 'console' backbone node" in str(errors[0])
        assert "found 2" in str(errors[0])

    def test_console_access_and_backbone_both_allowed(self, config_file):
        """Test that one console access and one console backbone are both allowed."""
        content = """
bridge_id: 1
access_nodes:
  - type: console
backbone_nodes:
  - type: console
"""
        path = config_file(content)
        parser = ConfigParser()
        errors = parser.parse(path)

        assert len(errors) == 0

    def test_three_console_access_nodes_reports_count(self, config_file):
        """Test that error message includes correct count for 3+ nodes."""
        content = """
bridge_id: 1
access_nodes:
  - type: console
  - type: console
  - type: console
backbone_nodes: []
"""
        path = config_file(content)
        parser = ConfigParser()
        errors = parser.parse(path)

        assert len(errors) == 1
        assert "found 3" in str(errors[0])

    def test_mixed_node_types_only_rejects_duplicates(self, config_file):
        """Test that only console duplicates are rejected, not other types."""
        content = """
bridge_id: 1
access_nodes:
  - type: console
  - type: console
  - type: meshtastic
    connect_method: serial
    address: /dev/ttyUSB0
  - type: meshtastic
    connect_method: tcp
    address: 192.168.1.100
backbone_nodes: []
"""
        path = config_file(content)
        parser = ConfigParser()
        errors = parser.parse(path)

        # Only one error: duplicate console access nodes
        # Multiple meshtastic nodes are allowed
        assert len(errors) == 1
        assert "console" in str(errors[0])

    def test_both_access_and_backbone_console_duplicates(self, config_file):
        """Test that both access and backbone console duplicates are reported."""
        content = """
bridge_id: 1
access_nodes:
  - type: console
  - type: console
backbone_nodes:
  - type: console
  - type: console
"""
        path = config_file(content)
        parser = ConfigParser()
        errors = parser.parse(path)

        assert len(errors) == 2
        error_text = " ".join(str(e) for e in errors)
        assert "access node" in error_text
        assert "backbone node" in error_text
