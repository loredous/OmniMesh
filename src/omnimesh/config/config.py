"""Configuration parsing for OmniMesh.

This module provides configuration parsing for OmniMesh bridges and nodes.
It uses a plugin system where node types register their configuration parsers.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from yaml import safe_load, YAMLError


@dataclass
class FieldSpec:
    """Specification for a configuration field."""

    field_type: type
    description: str
    default: Any = None
    example: Any = None


class ValidationError(Exception):
    """Raised when configuration validation fails."""

    def __repr__(self) -> str:
        return f"ValidationError({self.args[0]!r})" if self.args else "ValidationError()"


class NodeConfigParser(ABC):
    """Base class for node configuration parsers.

    Subclasses should define _required_fields and _optional_fields as class
    attributes with FieldSpec values for template generation and validation.

    Note:
        The _required_fields and _optional_fields dictionaries are shared across
        all instances and should never be modified at runtime. Define them as
        class attributes with their final values.
    """

    _required_fields: dict[str, FieldSpec] = {}
    _optional_fields: dict[str, FieldSpec] = {}

    def __init__(self) -> None:
        self._config: dict[str, Any] = {}

    def __repr__(self) -> str:
        return (
            f"{self.__class__.__name__}(required_fields={list(self._required_fields.keys())}, "
            f"optional_fields={list(self._optional_fields.keys())})"
        )

    def parse(self, config: dict[str, Any]) -> None:
        """Parse and store the configuration dictionary.

        Args:
            config: The configuration dictionary to parse
        """
        self._config = config

    def _check_field_type(self, value: Any, expected_type: type) -> bool:
        """Check if a value matches the expected type exactly.

        Uses strict type checking to avoid bool being accepted as int
        (since bool is a subclass of int in Python).

        Args:
            value: The value to check
            expected_type: The expected type

        Returns:
            True if the value matches the expected type
        """
        return isinstance(value, expected_type) and type(value) is expected_type

    def validate_config(self) -> list[ValidationError]:
        """Validate the parsed configuration.

        Returns:
            List of validation errors, empty if valid
        """
        errors = []

        # Check required fields
        for field_name, field_spec in self._required_fields.items():
            if field_name not in self._config:
                errors.append(
                    ValidationError(f"Missing required field: {field_name}")
                )
            elif not self._check_field_type(self._config[field_name], field_spec.field_type):
                errors.append(
                    ValidationError(
                        f"Incorrect type for field '{field_name}': "
                        f"expected {field_spec.field_type.__name__}, "
                        f"got {type(self._config[field_name]).__name__}"
                    )
                )

        # Check optional fields (if present)
        for field_name, field_spec in self._optional_fields.items():
            if field_name in self._config and self._config[field_name] is not None:
                if not self._check_field_type(self._config[field_name], field_spec.field_type):
                    errors.append(
                        ValidationError(
                            f"Incorrect type for field '{field_name}': "
                            f"expected {field_spec.field_type.__name__}, "
                            f"got {type(self._config[field_name]).__name__}"
                        )
                    )

        # Run any custom validation
        errors.extend(self.custom_validation())
        return errors

    def custom_validation(self) -> list[ValidationError]:
        """Override in subclasses for additional validation logic.

        Returns:
            List of validation errors from custom checks
        """
        return []

    @abstractmethod
    def create_node(self) -> Any:
        """Create a node instance from the parsed configuration.

        Returns:
            The configured node instance
        """
        pass

    def get_config_value(self, key: str, default: Any = None) -> Any:
        """Get a configuration value with an optional default.

        Args:
            key: The configuration key
            default: Default value if key is not present

        Returns:
            The configuration value or default
        """
        return self._config.get(key, default)

    @classmethod
    def generate_template_entry(cls) -> dict[str, Any]:
        """Generate a template configuration entry for this node type.

        Returns:
            Dictionary with example values for all fields
        """
        template: dict[str, Any] = {}

        for field_name, field_spec in cls._required_fields.items():
            if field_spec.example is not None:
                template[field_name] = field_spec.example
            elif field_spec.field_type == str:
                template[field_name] = f"<{field_name}>"
            elif field_spec.field_type == int:
                template[field_name] = 0
            elif field_spec.field_type == bool:
                template[field_name] = False
            else:
                template[field_name] = None

        for field_name, field_spec in cls._optional_fields.items():
            if field_spec.example is not None:
                template[field_name] = field_spec.example
            elif field_spec.default is not None:
                template[field_name] = field_spec.default
            elif field_spec.field_type == str:
                template[field_name] = f"<{field_name}>"
            elif field_spec.field_type == int:
                template[field_name] = 0
            elif field_spec.field_type == bool:
                template[field_name] = False
            else:
                template[field_name] = None

        return template

    @classmethod
    def get_field_comments(cls) -> list[str]:
        """Get comments describing each field for template generation.

        Returns:
            List of comment lines describing the fields
        """
        comments = []

        if cls._required_fields:
            comments.append("# Required fields:")
            for field_name, field_spec in cls._required_fields.items():
                type_name = field_spec.field_type.__name__
                comments.append(f"#   {field_name} ({type_name}): {field_spec.description}")

        if cls._optional_fields:
            comments.append("# Optional fields:")
            for field_name, field_spec in cls._optional_fields.items():
                type_name = field_spec.field_type.__name__
                default_str = f", default: {field_spec.default}" if field_spec.default is not None else ""
                comments.append(f"#   {field_name} ({type_name}): {field_spec.description}{default_str}")

        return comments


@dataclass
class ParsedNodeConfig:
    """Represents a parsed and validated node configuration."""

    node_type: str
    parser: NodeConfigParser


@dataclass
class ParsedConfig:
    """Represents a fully parsed bridge configuration."""

    bridge_id: int
    access_nodes: list[ParsedNodeConfig] = field(default_factory=list)
    backbone_nodes: list[ParsedNodeConfig] = field(default_factory=list)


class ConfigParser:
    """Main configuration parser for OmniMesh.

    Uses a plugin system where node types register their configuration parsers
    using the register_access_node_type() and register_backbone_node_type()
    class methods.
    """

    _access_node_types: dict[str, type[NodeConfigParser]] = {}
    _backbone_node_types: dict[str, type[NodeConfigParser]] = {}

    def __init__(self) -> None:
        self._config: ParsedConfig | None = None

    def __repr__(self) -> str:
        config_info = f"bridge_id={self._config.bridge_id}" if self._config else "unparsed"
        return f"ConfigParser({config_info})"

    @classmethod
    def register_access_node_type(
        cls, type_name: str, config_parser: type[NodeConfigParser]
    ) -> None:
        """Register an access node type with its configuration parser.

        Args:
            type_name: The type name used in configuration files
            config_parser: The NodeConfigParser subclass for this type
        """
        cls._access_node_types[type_name] = config_parser

    @classmethod
    def register_backbone_node_type(
        cls, type_name: str, config_parser: type[NodeConfigParser]
    ) -> None:
        """Register a backbone node type with its configuration parser.

        Args:
            type_name: The type name used in configuration files
            config_parser: The NodeConfigParser subclass for this type
        """
        cls._backbone_node_types[type_name] = config_parser

    def parse(self, config_file_path: str) -> list[ValidationError]:
        """Parse a configuration file.

        Args:
            config_file_path: Path to the YAML configuration file

        Returns:
            List of validation errors, empty if valid
        """
        errors: list[ValidationError] = []

        # Load the YAML file
        try:
            with open(config_file_path, "r") as file:
                config_data = safe_load(file)
        except FileNotFoundError:
            return [ValidationError(f"Configuration file not found: {config_file_path}")]
        except YAMLError as e:
            return [ValidationError(f"Invalid YAML syntax: {e}")]
        except Exception as e:
            return [ValidationError(f"Error reading configuration file: {e}")]

        if config_data is None:
            return [ValidationError("Configuration file is empty")]

        # Validate top-level structure
        if not isinstance(config_data, dict):
            return [ValidationError("Configuration must be a YAML mapping")]

        # Parse bridge_id (use strict type check to reject bool as int)
        if "bridge_id" not in config_data:
            errors.append(ValidationError("Missing required field: bridge_id"))
            bridge_id = 0
        else:
            bridge_id = config_data["bridge_id"]
            if not isinstance(bridge_id, int) or type(bridge_id) is bool:
                errors.append(
                    ValidationError(
                        f"bridge_id must be an integer, got {type(bridge_id).__name__}"
                    )
                )
                bridge_id = 0

        parsed = ParsedConfig(bridge_id=bridge_id)

        # Parse access_nodes
        access_nodes_config = config_data.get("access_nodes", [])
        if not isinstance(access_nodes_config, list):
            errors.append(ValidationError("access_nodes must be a list"))
        else:
            for i, node_config in enumerate(access_nodes_config):
                node_errors, parsed_node = self._parse_node_config(
                    node_config, "access", i
                )
                errors.extend(node_errors)
                if parsed_node is not None:
                    parsed.access_nodes.append(parsed_node)

        # Parse backbone_nodes
        backbone_nodes_config = config_data.get("backbone_nodes", [])
        if not isinstance(backbone_nodes_config, list):
            errors.append(ValidationError("backbone_nodes must be a list"))
        else:
            for i, node_config in enumerate(backbone_nodes_config):
                node_errors, parsed_node = self._parse_node_config(
                    node_config, "backbone", i
                )
                errors.extend(node_errors)
                if parsed_node is not None:
                    parsed.backbone_nodes.append(parsed_node)

        # Validate singleton node types (e.g., console nodes that use stdin)
        errors.extend(self._validate_singleton_node_types(parsed))

        self._config = parsed
        return errors

    def _validate_singleton_node_types(
        self, parsed: ParsedConfig
    ) -> list[ValidationError]:
        """Validate that singleton node types appear at most once.

        Some node types (like console nodes that read from stdin) can only
        have one instance per bridge.

        Args:
            parsed: The parsed configuration to validate

        Returns:
            List of validation errors for duplicate singleton nodes
        """
        errors: list[ValidationError] = []

        # Node types that can only appear once per bridge
        singleton_access_types = {"console"}
        singleton_backbone_types = {"console"}

        # Check access nodes
        for node_type in singleton_access_types:
            count = sum(1 for n in parsed.access_nodes if n.node_type == node_type)
            if count > 1:
                errors.append(
                    ValidationError(
                        f"Only one '{node_type}' access node is allowed per bridge "
                        f"(found {count})"
                    )
                )

        # Check backbone nodes
        for node_type in singleton_backbone_types:
            count = sum(1 for n in parsed.backbone_nodes if n.node_type == node_type)
            if count > 1:
                errors.append(
                    ValidationError(
                        f"Only one '{node_type}' backbone node is allowed per bridge "
                        f"(found {count})"
                    )
                )

        return errors

    def _parse_node_config(
        self, node_config: Any, layer: str, index: int
    ) -> tuple[list[ValidationError], ParsedNodeConfig | None]:
        """Parse a single node configuration.

        Args:
            node_config: The node configuration dictionary
            layer: "access" or "backbone"
            index: The index of this node in the list

        Returns:
            Tuple of (errors, parsed_node_config or None)
        """
        errors: list[ValidationError] = []
        prefix = f"{layer}_nodes[{index}]"

        if not isinstance(node_config, dict):
            errors.append(ValidationError(f"{prefix}: must be a mapping"))
            return errors, None

        # Get the node type
        node_type = node_config.get("type")
        if node_type is None:
            errors.append(ValidationError(f"{prefix}: missing required field 'type'"))
            return errors, None

        # Look up the parser
        if layer == "access":
            type_registry = self._access_node_types
        else:
            type_registry = self._backbone_node_types

        if node_type not in type_registry:
            registered_types = ", ".join(type_registry.keys()) or "(none)"
            errors.append(
                ValidationError(
                    f"{prefix}: unknown {layer} node type '{node_type}'. "
                    f"Registered types: {registered_types}"
                )
            )
            return errors, None

        # Create a fresh parser instance for this node
        parser_class = type_registry[node_type]
        if not isinstance(parser_class, type) or not issubclass(parser_class, NodeConfigParser):
            raise TypeError(
                f"Registered parser for node type '{node_type}' must be a "
                f"NodeConfigParser subclass, got {type(parser_class)!r}"
            )
        parser = parser_class()

        # Parse and validate
        parser.parse(node_config)
        validation_errors = parser.validate_config()

        for error in validation_errors:
            errors.append(ValidationError(f"{prefix}: {error}"))

        if validation_errors:
            return errors, None

        return errors, ParsedNodeConfig(node_type=node_type, parser=parser)

    def get_parsed_config(self) -> ParsedConfig | None:
        """Get the parsed configuration.

        Returns:
            The parsed configuration, or None if not yet parsed
        """
        return self._config

    def create_bridge(self) -> Any:
        """Create a configured bridge from the parsed configuration.

        This method assumes that :meth:`parse` has been called and that the
        caller has verified it returned no validation errors. Calling this
        method after a failed parse may result in a bridge constructed from
        an incomplete configuration.

        Returns:
            A configured OmnimeshBridge instance

        Raises:
            RuntimeError: If configuration has not been parsed
        """
        if self._config is None:
            raise RuntimeError("Configuration has not been parsed")

        # Import here to avoid circular imports
        from omnimesh.bridge import OmnimeshBridge

        bridge = OmnimeshBridge(bridge_id=self._config.bridge_id)

        # Create and add access nodes
        for node_config in self._config.access_nodes:
            node = node_config.parser.create_node()
            bridge.add_access_node(node)

        # Create and add backbone nodes
        for node_config in self._config.backbone_nodes:
            node = node_config.parser.create_node()
            bridge.add_backbone_node(node)

        return bridge

    @classmethod
    def generate_template(cls) -> str:
        """Generate a configuration template with all registered node types.

        Returns:
            A YAML string containing an example configuration
        """
        lines = [
            "# OmniMesh Configuration Template",
            "#",
            "# This file configures an OmniMesh bridge with access and backbone nodes.",
            "# Access nodes connect to local mesh networks (e.g., Meshtastic).",
            "# Backbone nodes connect to the inter-bridge backbone network (e.g., Meshcore).",
            "",
            "# Unique identifier for this bridge (integer)",
            "bridge_id: 1",
            "",
            "# Access layer nodes - connect to local mesh networks",
            "access_nodes:",
        ]

        # Add access node type templates
        if not cls._access_node_types:
            lines.append("  # No access node types registered")
        else:
            for type_name, parser in cls._access_node_types.items():
                lines.append(f"  # --- {type_name} access node ---")
                for comment in parser.get_field_comments():
                    lines.append(f"  {comment}")
                lines.append(f"  - type: {type_name}")

                template = parser.generate_template_entry()
                for key, value in template.items():
                    if key != "type":
                        if isinstance(value, str):
                            lines.append(f"    {key}: \"{value}\"")
                        else:
                            lines.append(f"    {key}: {value}")
                lines.append("")

        lines.append("# Backbone layer nodes - connect to inter-bridge backbone")
        lines.append("backbone_nodes:")

        # Add backbone node type templates
        if not cls._backbone_node_types:
            lines.append("  # No backbone node types registered")
        else:
            for type_name, parser in cls._backbone_node_types.items():
                lines.append(f"  # --- {type_name} backbone node ---")
                for comment in parser.get_field_comments():
                    lines.append(f"  {comment}")
                lines.append(f"  - type: {type_name}")

                template = parser.generate_template_entry()
                for key, value in template.items():
                    if key != "type":
                        if isinstance(value, str):
                            lines.append(f"    {key}: \"{value}\"")
                        else:
                            lines.append(f"    {key}: {value}")
                lines.append("")

        return "\n".join(lines)
