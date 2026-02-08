import pytest
import pytest_asyncio


@pytest.mark.asyncio
async def test_register(client):
    resp = await client.post("/register", data={"email": "new@test.com", "password": "password123"}, follow_redirects=False)
    assert resp.status_code == 303
    assert "session" in resp.cookies


@pytest.mark.asyncio
async def test_register_short_password(client):
    resp = await client.post("/register", data={"email": "new@test.com", "password": "short"})
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_register_duplicate(client):
    await client.post("/register", data={"email": "dup@test.com", "password": "password123"}, follow_redirects=False)
    resp = await client.post("/register", data={"email": "dup@test.com", "password": "password123"})
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_login_success(client):
    await client.post("/register", data={"email": "login@test.com", "password": "password123"}, follow_redirects=False)
    resp = await client.post("/login", data={"email": "login@test.com", "password": "password123"}, follow_redirects=False)
    assert resp.status_code == 303


@pytest.mark.asyncio
async def test_login_bad_password(client):
    await client.post("/register", data={"email": "login2@test.com", "password": "password123"}, follow_redirects=False)
    resp = await client.post("/login", data={"email": "login2@test.com", "password": "wrong"})
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_login_page(client):
    resp = await client.get("/login")
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_register_page(client):
    resp = await client.get("/register")
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_logout(auth_client):
    resp = await auth_client.get("/logout", follow_redirects=False)
    assert resp.status_code == 303
