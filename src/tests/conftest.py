"""Pytest configuration for OmniMesh tests."""

import asyncio

import pytest


@pytest.fixture(autouse=True)
def event_loop_policy():
    """Use default event loop policy."""
    policy = asyncio.DefaultEventLoopPolicy()
    asyncio.set_event_loop_policy(policy)
    return policy
