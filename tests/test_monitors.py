import pytest


@pytest.mark.asyncio
async def test_dashboard_requires_auth(client):
    resp = await client.get("/dashboard", follow_redirects=False)
    assert resp.status_code == 303


@pytest.mark.asyncio
async def test_dashboard(auth_client):
    resp = await auth_client.get("/dashboard")
    assert resp.status_code == 200
    assert b"Dashboard" in resp.content


@pytest.mark.asyncio
async def test_create_monitor(auth_client):
    resp = await auth_client.post("/monitors/create", data={
        "name": "Test HTTP", "monitor_type": "http", "url": "https://example.com",
        "method": "GET", "interval_seconds": "300", "retries": "1",
        "timeout_seconds": "30", "category": "Website",
    }, follow_redirects=False)
    assert resp.status_code == 303


@pytest.mark.asyncio
async def test_create_and_view_monitor(auth_client):
    await auth_client.post("/monitors/create", data={
        "name": "View Test", "monitor_type": "http", "url": "https://example.com",
        "method": "GET", "interval_seconds": "300", "retries": "1",
        "timeout_seconds": "30", "category": "API",
    }, follow_redirects=False)
    resp = await auth_client.get("/dashboard")
    assert b"View Test" in resp.content


@pytest.mark.asyncio
async def test_delete_monitor(auth_client):
    await auth_client.post("/monitors/create", data={
        "name": "Delete Me", "monitor_type": "http", "url": "https://example.com",
        "method": "GET", "interval_seconds": "300", "retries": "1",
        "timeout_seconds": "30", "category": "Website",
    }, follow_redirects=False)
    resp = await auth_client.post("/monitors/1/delete", follow_redirects=False)
    assert resp.status_code == 303


@pytest.mark.asyncio
async def test_monitor_form(auth_client):
    resp = await auth_client.get("/monitors/new")
    assert resp.status_code == 200
