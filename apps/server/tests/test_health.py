from __future__ import annotations

import httpx
import pytest


@pytest.mark.asyncio
async def test_health_live_and_ready_ok(app_client: httpx.AsyncClient) -> None:
    live = await app_client.get("/health/live")
    assert live.status_code == 200
    assert live.json() == {"status": "ok"}

    ready = await app_client.get("/health/ready")
    assert ready.status_code == 200
    body = ready.json()
    assert body["status"] == "ready"
    assert body["database"] == "ok"
    assert body["accepting_writes"] is True
    assert body["queue_depth"] == 0
    assert body["queue_capacity"] >= 100


@pytest.mark.asyncio
async def test_health_ready_returns_503_when_queue_backpressured(
    app_client: httpx.AsyncClient,
) -> None:
    app = app_client.app  # type: ignore[attr-defined]
    app.state.batch_queue.depth = app.state.batch_queue.capacity
    ready = await app_client.get("/health/ready")
    assert ready.status_code == 503
    body = ready.json()
    assert body["status"] == "not_ready"
    assert body["accepting_writes"] is False
