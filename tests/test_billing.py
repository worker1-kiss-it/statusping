import json
import pytest
from unittest.mock import patch, MagicMock


@pytest.mark.asyncio
async def test_checkout_requires_auth(client):
    resp = await client.post("/billing/checkout", data={"plan": "starter"}, follow_redirects=False)
    assert resp.status_code == 303


@pytest.mark.asyncio
async def test_webhook_invalid_sig(client):
    resp = await client.post("/billing/webhook", content=b'{}', headers={"stripe-signature": "bad"})
    assert resp.status_code == 400
