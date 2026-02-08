import pytest
from sqlalchemy import select
from app.models import User


@pytest.mark.asyncio
async def test_status_page_not_found(client):
    resp = await client.get("/status/nonexistent")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_status_page_exists(auth_client, db):
    result = await db.execute(select(User).where(User.email == "test@test.com"))
    user = result.scalar_one()
    resp = await auth_client.get(f"/status/{user.status_page_slug}")
    assert resp.status_code == 200
    assert b"All Systems Operational" in resp.content


@pytest.mark.asyncio
async def test_subscribe(auth_client, db):
    result = await db.execute(select(User).where(User.email == "test@test.com"))
    user = result.scalar_one()
    resp = await auth_client.post(
        f"/status/{user.status_page_slug}/subscribe",
        data={"email": "sub@test.com"}, follow_redirects=False
    )
    assert resp.status_code == 303
