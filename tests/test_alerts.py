import json
import pytest
from unittest.mock import MagicMock, patch, AsyncMock
from app.alerts import dispatch_alert, send_webhook_alert
from app.models import AlertChannel, Monitor


def make_channel(ctype, config):
    ch = MagicMock(spec=AlertChannel)
    ch.channel_type = ctype
    ch.config_json = json.dumps(config)
    return ch


def make_monitor():
    m = MagicMock(spec=Monitor)
    m.name = "Test Monitor"
    m.url = "https://example.com"
    m.host = None
    m.port = None
    return m


@pytest.mark.asyncio
async def test_dispatch_webhook():
    import respx
    import httpx
    ch = make_channel("webhook", {"url": "https://hooks.example.com/test"})
    mon = make_monitor()
    with respx.mock:
        route = respx.post("https://hooks.example.com/test").mock(return_value=httpx.Response(200))
        await dispatch_alert(ch, mon, "down", "Connection refused")
    assert route.called


@pytest.mark.asyncio
async def test_dispatch_email():
    ch = make_channel("email", {"email": "user@test.com"})
    mon = make_monitor()
    with patch("app.alerts.smtplib") as mock_smtp:
        mock_server = MagicMock()
        mock_smtp.SMTP.return_value.__enter__ = MagicMock(return_value=mock_server)
        mock_smtp.SMTP.return_value.__exit__ = MagicMock(return_value=False)
        await dispatch_alert(ch, mon, "down", "Error")


@pytest.mark.asyncio
async def test_dispatch_telegram():
    import respx
    import httpx
    ch = make_channel("telegram", {"chat_id": "123456"})
    mon = make_monitor()
    with respx.mock:
        route = respx.post(url__regex=r".*api.telegram.org.*").mock(return_value=httpx.Response(200, json={"ok": True}))
        await dispatch_alert(ch, mon, "down", "Timeout")
    assert route.called
