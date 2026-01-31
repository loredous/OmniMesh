from argparse import Namespace
from typing import Any
from yaml import safe_load


class ConfigParser:
    _access_node_types: dict[str, "NodeConfigParser"] = {}
    _backbone_node_types: dict[str, "NodeConfigParser"] = {}
    _config: Namespace | None = None

    @classmethod
    def register_access_node_type(cls, type_name: str, config_parser: "NodeConfigParser") -> None:
        cls._access_node_types[type_name] = config_parser

    @classmethod
    def register_backbone_node_type(cls, type_name: str, config_parser: "NodeConfigParser") -> None:
        cls._backbone_node_types[type_name] = config_parser

    def parse(self, config_file_path: str) -> list["ValidationError"]:
        config_data: dict[str, Any] = {}
        # Placeholder for actual file parsing logic
        with open(config_file_path, 'r') as file:
            config_data = safe_load(file)
        self._config = Namespace(**config_data)
        return []
        

class ValidationError(Exception):
    pass

class NodeConfigParser:
    _required_fields: dict[str, type] = {}
    _optional_fields: dict[str, type] = {}
    _config: dict[str, Any] = {}

    def validate_config(self) -> list[ValidationError]:
        errors = []
        for field, field_type in self._required_fields.items():
            if field not in self._config:
                errors.append(ValidationError(f"Missing required field: {field}"))
            elif not isinstance(self._config[field], field_type):
                errors.append(ValidationError(f"Incorrect type for field: {field}, expected {field_type.__name__}"))
        for field, field_type in self._optional_fields.items():
            if field in self._config and not isinstance(self._config[field], field_type):
                errors.append(ValidationError(f"Incorrect type for field: {field}, expected {field_type.__name__}"))
        errors += self.custom_validation()
        return errors
    
    def custom_validation(self) -> list[ValidationError]:
        return []