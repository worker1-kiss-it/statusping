import pytest
import respx
import httpx
from unittest.mock import MagicMock
from app.checker import check_http, check_tcp, check_ssl
from app.models import Monitor, MonitorType, MonitorStatus


def make_monitor(**kwargs):
    m = MagicMock(spec=Monitor)
    m.monitor_type = kwargs.get("monitor_type", MonitorType.HTTP.value)
    m.url = kwargs.get("url", "https://example.com")
    m.host = kwargs.get("host", None)
    m.port = kwargs.get("port", None)
    m.method = kwargs.get("method", "GET")
    m.headers_json = kwargs.get("headers_json", None)
    m.body = kwargs.get("body", None)
    m.keyword = kwargs.get("keyword", None)
    m.keyword_should_contain = kwargs.get("keyword_should_contain", True)
    m.json_path = kwargs.get("json_path", None)
    m.json_expected = kwargs.get("json_expected", None)
    m.expected_status_code = kwargs.get("expected_status_code", None)
    m.timeout_seconds = kwargs.get("timeout_seconds", 10)
    return m


@pytest.mark.asyncio
async def test_http_check_success():
    mon = make_monitor()
    with respx.mock:
        respx.get("https://example.com").mock(return_value=httpx.Response(200, text="OK"))
        async with httpx.AsyncClient() as client:
            status, rt, code, err = await check_http(mon, client)
    assert status == MonitorStatus.UP.value
    assert code == 200


@pytest.mark.asyncio
async def test_http_check_failure():
    mon = make_monitor()
    with respx.mock:
        respx.get("https://example.com").mock(return_value=httpx.Response(500, text="Error"))
        async with httpx.AsyncClient() as client:
            status, rt, code, err = await check_http(mon, client)
    assert status == MonitorStatus.DOWN.value
    assert code == 500


@pytest.mark.asyncio
async def test_keyword_check_found():
    mon = make_monitor(monitor_type=MonitorType.KEYWORD.value, keyword="alive")
    with respx.mock:
        respx.get("https://example.com").mock(return_value=httpx.Response(200, text="I am alive"))
        async with httpx.AsyncClient() as client:
            status, _, _, _ = await check_http(mon, client)
    assert status == MonitorStatus.UP.value


@pytest.mark.asyncio
async def test_keyword_check_missing():
    mon = make_monitor(monitor_type=MonitorType.KEYWORD.value, keyword="alive")
    with respx.mock:
        respx.get("https://example.com").mock(return_value=httpx.Response(200, text="dead"))
        async with httpx.AsyncClient() as client:
            status, _, _, err = await check_http(mon, client)
    assert status == MonitorStatus.DOWN.value


@pytest.mark.asyncio
async def test_json_field_check():
    mon = make_monitor(monitor_type=MonitorType.JSON_FIELD.value, json_path="status", json_expected="ok")
    with respx.mock:
        respx.get("https://example.com").mock(return_value=httpx.Response(200, json={"status": "ok"}))
        async with httpx.AsyncClient() as client:
            status, _, _, _ = await check_http(mon, client)
    assert status == MonitorStatus.UP.value


@pytest.mark.asyncio
async def test_status_code_check():
    mon = make_monitor(monitor_type=MonitorType.STATUS_CODE.value, expected_status_code=201)
    with respx.mock:
        respx.get("https://example.com").mock(return_value=httpx.Response(200, text="OK"))
        async with httpx.AsyncClient() as client:
            status, _, code, _ = await check_http(mon, client)
    assert status == MonitorStatus.DOWN.value


@pytest.mark.asyncio
async def test_http_timeout():
    mon = make_monitor(timeout_seconds=0.001)
    with respx.mock:
        respx.get("https://example.com").mock(side_effect=httpx.TimeoutException("timeout"))
        async with httpx.AsyncClient() as client:
            status, _, _, err = await check_http(mon, client)
    assert status == MonitorStatus.DOWN.value
    assert "Timeout" in err
