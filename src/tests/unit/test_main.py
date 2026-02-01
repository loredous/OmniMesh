"""Tests for the main module CLI."""

import sys
from unittest.mock import patch

import pytest

from omnimesh import main


class TestMainCLI:
    """Test the main CLI interface."""

    def test_generate_template_flag(self):
        """Test that --generate-config-template outputs a template and exits."""
        with patch.object(sys, "argv", ["omnimesh", "--generate-config-template"]):
            with pytest.raises(SystemExit) as exc_info:
                main.main()
            assert exc_info.value.code == 0

    def test_short_generate_template_flag(self):
        """Test that -t outputs a template and exits."""
        with patch.object(sys, "argv", ["omnimesh", "-t"]):
            with pytest.raises(SystemExit) as exc_info:
                main.main()
            assert exc_info.value.code == 0

    def test_missing_config_shows_error(self, capsys):
        """Test that missing config file shows error and exits with code 1."""
        with patch.object(sys, "argv", ["omnimesh"]):
            with pytest.raises(SystemExit) as exc_info:
                main.main()
            assert exc_info.value.code == 1

        captured = capsys.readouterr()
        assert "No configuration file specified" in captured.err

    def test_nonexistent_config_file_shows_error(self, capsys):
        """Test that a nonexistent config file shows error."""
        with patch.object(sys, "argv", ["omnimesh", "-c", "/nonexistent/path/config.yaml"]):
            with pytest.raises(SystemExit) as exc_info:
                main.main()
            assert exc_info.value.code == 1

        captured = capsys.readouterr()
        assert "Configuration file not found" in captured.err


class TestParseArgs:
    """Test argument parsing."""

    def test_parse_config_flag(self):
        """Test parsing --config flag."""
        with patch.object(sys, "argv", ["omnimesh", "--config", "test.yaml"]):
            args = main.parse_args()
            assert args.config == "test.yaml"

    def test_parse_short_config_flag(self):
        """Test parsing -c flag."""
        with patch.object(sys, "argv", ["omnimesh", "-c", "test.yaml"]):
            args = main.parse_args()
            assert args.config == "test.yaml"

    def test_parse_generate_template_flag(self):
        """Test parsing --generate-config-template flag."""
        with patch.object(sys, "argv", ["omnimesh", "--generate-config-template"]):
            args = main.parse_args()
            assert args.generate_template is True

    def test_parse_verbose_flag(self):
        """Test parsing --verbose flag."""
        with patch.object(sys, "argv", ["omnimesh", "-c", "test.yaml", "-v"]):
            args = main.parse_args()
            assert args.verbose is True

    def test_defaults(self):
        """Test default values."""
        with patch.object(sys, "argv", ["omnimesh"]):
            args = main.parse_args()
            assert args.config is None
            assert args.generate_template is False
            assert args.verbose is False
