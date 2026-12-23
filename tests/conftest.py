import asyncio

import pytest


@pytest.fixture
def no_sleep(monkeypatch):
    """Make waiting instant, while still letting other tasks run."""
    real_sleep = asyncio.sleep
    slept = []

    async def sleep(seconds):
        slept.append(seconds)
        await real_sleep(0)

    monkeypatch.setattr(asyncio, "sleep", sleep)
    return slept


@pytest.fixture
def answers(monkeypatch):
    """Type these answers at the prompts, in order. Running out is an error."""
    queue = []
    monkeypatch.setattr("builtins.input", lambda prompt="": queue.pop(0))
    return queue
