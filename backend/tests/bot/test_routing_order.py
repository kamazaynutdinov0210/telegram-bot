"""Regression tests for root cause A: callback routing order.

The catch-all callback guard must be registered LAST so feature routers
handle their own callbacks first.  These tests feed real Update objects
through the dispatcher and assert the correct handler runs.

The fixture ``harness`` sets up the global dispatcher via
``register_routers(dp)``, so all tests share the same correctly-ordered
dispatcher.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from tests.bot.harness import DispatcherHarness


@pytest.fixture
async def harness() -> DispatcherHarness:
    """Build a dispatcher with handlers registered in the correct order."""
    return await DispatcherHarness.create()


@pytest.mark.asyncio
async def test_item_view_reaches_feature_handler_not_guard(harness) -> None:
    """Pressing item:view|<uuid> should show the item card, not "Unknown action".

    Before fix A, the catch-all guard was registered first and intercepted
    every callback, so item:view returned "❗ Unknown action".
    """
    fake_id = uuid4()
    await harness.press(123, f"item:view|{fake_id}", message_id=5)

    texts = harness.all_texts()
    assert texts, "No response sent to user — callback was not handled"
    # Filter out None values that can appear from answerCallbackQuery calls
    str_texts = [t for t in texts if t is not None]
    joined = " | ".join(str_texts)
    assert "Unknown action" not in joined, (
        f"Catch-all guard shadowed item:view handler. Got: {joined}"
    )
    assert "not found or not yours" in joined.lower(), (
        f"Expected item-not-found handler response. Got: {joined}"
    )


@pytest.mark.asyncio
async def test_unknown_callback_still_reaches_guard(harness) -> None:
    """Truly unknown callback data should still reach the catch-all guard."""
    await harness.press(123, "completely:unknown:callback", message_id=9)

    texts = harness.all_texts()
    assert texts, "No response sent to user"
    # Filter out None values
    str_texts = [t for t in texts if t is not None]
    joined = " | ".join(str_texts)
    assert "Unknown action" in joined or "isn't available anymore" in joined, (
        f"Expected guard response for unknown callback. Got: {joined}"
    )


@pytest.mark.asyncio
async def test_dp_guard_is_last(harness) -> None:
    """Assert the harness dispatcher has the guard as its last sub-sub-router."""
    from app.bot.handlers.callback_guard import router as guard_router

    sub = harness.dp.sub_routers
    guard_index = None
    for i, r in enumerate(sub):
        if r is guard_router:
            guard_index = i
            break
    assert guard_index is not None, "Guard router not found in sub_routers"
    assert guard_index == len(sub) - 1, (
        f"Guard router is not last. Order: "
        f"[{', '.join(type(r).__name__ for i, r in enumerate(sub) if i != guard_index)}], "
        f"(guard at {guard_index})]"
    )
    # Verify at least one feature router precedes it.
    feature_before = sum(
        1 for r in sub[:guard_index] if r is not guard_router
    )
    assert feature_before > 0, "No feature routers registered before the guard"