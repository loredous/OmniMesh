"""OmniMesh CLI entry point.

This module provides the command-line interface for running an OmniMesh bridge.
"""

import argparse
import asyncio
import sys
import logging
from logging import basicConfig, DEBUG, INFO

from omnimesh.config.config import ConfigParser

# Import node modules to trigger registration of their config parsers.
# These imports have side effects (calling ConfigParser.register_*_node_type)
# and must be kept even though the modules are not directly referenced.
import omnimesh.nodes.console.node  # noqa: F401
import omnimesh.nodes.meshtastic.node  # noqa: F401
import omnimesh.nodes.meshcore.node  # noqa: F401


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments.

    Returns:
        Parsed arguments namespace
    """
    parser = argparse.ArgumentParser(
        prog="omnimesh",
        description="OmniMesh - Bridge Meshtastic and Meshcore mesh networks",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  omnimesh --config bridge.yaml          Run with a configuration file
  omnimesh --generate-config-template    Output a configuration template
  omnimesh -t > bridge.yaml              Save template to a file
        """,
    )

    parser.add_argument(
        "-c", "--config",
        metavar="FILE",
        help="Path to the YAML configuration file"
    )

    parser.add_argument(
        "-t", "--generate-config-template",
        action="store_true",
        dest="generate_template",
        help="Output a configuration template with all node types and exit",
    )

    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable verbose (debug) logging",
    )

    return parser.parse_args()


async def run_bridge(config_path: str, verbose: bool = False) -> int:
    """Run the OmniMesh bridge with the given configuration.

    Args:
        config_path: Path to the configuration file
        verbose: Enable debug logging

    Returns:
        Exit code (0 for success, non-zero for error)
    """
    # Configure logging
    log_level = DEBUG if verbose else INFO
    basicConfig(
        level=log_level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        force=True,
    )
    logger = logging.getLogger(__name__)
    logger.debug("Verbose logging enabled")

    # Parse configuration
    parser = ConfigParser()
    errors = parser.parse(config_path)

    if errors:
        logger.error("Configuration errors:")
        for error in errors:
            logger.error(f"  - {error}")
        return 1

    # Create and start the bridge
    bridge = None
    try:
        bridge = parser.create_bridge()
        config = parser.get_parsed_config()
        # config is guaranteed to be set after successful parse() with no errors
        logger.info(f"Starting OmniMesh bridge (ID: {config.bridge_id})...")

        await bridge.start()

        # Run until interrupted
        try:
            while True:
                await asyncio.sleep(1)
        except asyncio.CancelledError:
            pass

        logger.info("OmniMesh bridge stopped.")
        return 0

    except Exception as e:
        logger.error(f"Error running bridge: {e}")
        return 1

    finally:
        # Ensure bridge cleanup happens even if an exception occurred
        if bridge is not None:
            try:
                await bridge.stop()
            except Exception:
                pass  # Ignore cleanup errors


def main() -> None:
    """Main entry point for the OmniMesh CLI."""
    args = parse_args()

    # Handle template generation
    if args.generate_template:
        template = ConfigParser.generate_template()
        print(template)
        sys.exit(0)

    # Check for config file
    if args.config is None:
        print("Error: No configuration file specified.", file=sys.stderr)
        print("Use --config FILE to specify a configuration file,", file=sys.stderr)
        print("or --generate-config-template to create a template.", file=sys.stderr)
        sys.exit(1)

    # Run the bridge
    try:
        exit_code = asyncio.run(run_bridge(args.config, args.verbose))
        sys.exit(exit_code)
    except KeyboardInterrupt:
        print("\nInterrupted by user.")
        sys.exit(0)


if __name__ == "__main__":
    main()
