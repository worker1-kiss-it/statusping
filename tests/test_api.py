import pytest
from sqlalchemy import select
from app.models import User, PlanTier


@pytest.mark.asyncio
async def test_api_requires_key(client):
    resp = await client.get("/api/monitors")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_api_requires_pro(auth_client, db):
    result = await db.execute(select(User).where(User.email == "test@test.com"))
    user = result.scalar_one()
    resp = await auth_client.get("/api/monitors", headers={"X-API-Key": user.api_key})
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_api_list_monitors(auth_client, db):
    result = await db.execute(select(User).where(User.email == "test@test.com"))
    user = result.scalar_one()
    user.plan = PlanTier.PRO.value
    await db.commit()
    resp = await auth_client.get("/api/monitors", headers={"X-API-Key": user.api_key})
    assert resp.status_code == 200
    assert resp.json() == []


@pytest.mark.asyncio
async def test_api_create_monitor(auth_client, db):
    result = await db.execute(select(User).where(User.email == "test@test.com"))
    user = result.scalar_one()
    user.plan = PlanTier.PRO.value
    await db.commit()
    resp = await auth_client.post("/api/monitors", json={
        "name": "API Test", "type": "http", "url": "https://example.com"
    }, headers={"X-API-Key": user.api_key})
    assert resp.status_code == 200
    assert resp.json()["name"] == "API Test"
