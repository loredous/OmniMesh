"""Pytest configuration for OmniMesh tests."""

import asyncio

import pytest

# Configure pytest-asyncio to auto-detect async tests
pytest_plugins = ["pytest_asyncio"]


@pytest.fixture(autouse=True)
def event_loop_policy():
    """Use default event loop policy."""
    policy = asyncio.DefaultEventLoopPolicy()
    asyncio.set_event_loop_policy(policy)
    return policy
