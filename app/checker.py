import asyncio
import json
import logging
import ssl
import socket
import time
from datetime import datetime, timedelta
from typing import Optional

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session
from app.models import Monitor, MonitorCheck, MonitorStatus, MonitorType, AlertChannel, Incident
from app.alerts import dispatch_alert

logger = logging.getLogger(__name__)


async def check_http(monitor: Monitor, client: httpx.AsyncClient) -> tuple[str, float | None, int | None, str | None]:
    """Perform an HTTP check. Returns (status, response_time_ms, status_code, error)."""
    try:
        headers = json.loads(monitor.headers_json) if monitor.headers_json else {}
        start = time.monotonic()
        response = await client.request(
            method=monitor.method or "GET",
            url=monitor.url,
            headers=headers,
            content=monitor.body.encode() if monitor.body else None,
            timeout=monitor.timeout_seconds,
        )
        elapsed_ms = (time.monotonic() - start) * 1000

        # Status code validation
        if monitor.monitor_type == MonitorType.STATUS_CODE.value:
            if monitor.expected_status_code and response.status_code != monitor.expected_status_code:
                return MonitorStatus.DOWN.value, elapsed_ms, response.status_code, f"Expected {monitor.expected_status_code}, got {response.status_code}"
            return MonitorStatus.UP.value, elapsed_ms, response.status_code, None

        # Keyword check
        if monitor.monitor_type == MonitorType.KEYWORD.value:
            text = response.text
            contains = monitor.keyword in text if monitor.keyword else True
            if monitor.keyword_should_contain and not contains:
                return MonitorStatus.DOWN.value, elapsed_ms, response.status_code, f"Keyword '{monitor.keyword}' not found"
            if not monitor.keyword_should_contain and contains:
                return MonitorStatus.DOWN.value, elapsed_ms, response.status_code, f"Keyword '{monitor.keyword}' found (should not contain)"
            return MonitorStatus.UP.value, elapsed_ms, response.status_code, None

        # JSON field check
        if monitor.monitor_type == MonitorType.JSON_FIELD.value:
            try:
                data = response.json()
                parts = monitor.json_path.split(".") if monitor.json_path else []
                val = data
                for p in parts:
                    if isinstance(val, dict):
                        val = val[p]
                    elif isinstance(val, list):
                        val = val[int(p)]
                if str(val) != str(monitor.json_expected):
                    return MonitorStatus.DOWN.value, elapsed_ms, response.status_code, f"JSON {monitor.json_path}={val}, expected {monitor.json_expected}"
            except Exception as e:
                return MonitorStatus.DOWN.value, elapsed_ms, response.status_code, f"JSON parse error: {e}"
            return MonitorStatus.UP.value, elapsed_ms, response.status_code, None

        # Default HTTP check
        if response.status_code >= 400:
            return MonitorStatus.DOWN.value, elapsed_ms, response.status_code, f"HTTP {response.status_code}"
        return MonitorStatus.UP.value, elapsed_ms, response.status_code, None

    except httpx.TimeoutException:
        return MonitorStatus.DOWN.value, None, None, "Timeout"
    except Exception as e:
        return MonitorStatus.DOWN.value, None, None, str(e)[:500]


async def check_tcp(monitor: Monitor) -> tuple[str, float | None, int | None, str | None]:
    try:
        start = time.monotonic()
        _, writer = await asyncio.wait_for(
            asyncio.open_connection(monitor.host, monitor.port),
            timeout=monitor.timeout_seconds,
        )
        elapsed_ms = (time.monotonic() - start) * 1000
        writer.close()
        await writer.wait_closed()
        return MonitorStatus.UP.value, elapsed_ms, None, None
    except asyncio.TimeoutError:
        return MonitorStatus.DOWN.value, None, None, "Connection timeout"
    except Exception as e:
        return MonitorStatus.DOWN.value, None, None, str(e)[:500]


async def check_ssl(monitor: Monitor) -> tuple[str, float | None, int | None, str | None]:
    try:
        hostname = monitor.host or (monitor.url.split("://")[1].split("/")[0].split(":")[0] if monitor.url else "")
        port = monitor.port or 443
        ctx = ssl.create_default_context()
        start = time.monotonic()
        with socket.create_connection((hostname, port), timeout=monitor.timeout_seconds) as sock:
            with ctx.wrap_socket(sock, server_hostname=hostname) as ssock:
                cert = ssock.getpeercert()
        elapsed_ms = (time.monotonic() - start) * 1000
        not_after = datetime.strptime(cert["notAfter"], "%b %d %H:%M:%S %Y %Z")
        days_left = (not_after - datetime.utcnow()).days
        if days_left < 0:
            return MonitorStatus.DOWN.value, elapsed_ms, None, f"SSL certificate expired {abs(days_left)} days ago"
        if days_left < 14:
            return MonitorStatus.DEGRADED.value, elapsed_ms, None, f"SSL expires in {days_left} days"
        return MonitorStatus.UP.value, elapsed_ms, None, f"SSL valid, expires in {days_left} days"
    except Exception as e:
        return MonitorStatus.DOWN.value, None, None, str(e)[:500]


async def run_check(monitor: Monitor, client: httpx.AsyncClient) -> tuple[str, float | None, int | None, str | None]:
    mt = monitor.monitor_type
    if mt == MonitorType.TCP.value:
        return await check_tcp(monitor)
    elif mt == MonitorType.SSL.value:
        return await check_ssl(monitor)
    else:
        return await check_http(monitor, client)


async def check_monitor(monitor: Monitor):
    """Run check with retries, record result, handle state changes."""
    async with httpx.AsyncClient(follow_redirects=True) as client:
        status, resp_time, status_code, error = None, None, None, None
        for attempt in range(max(1, monitor.retries)):
            status, resp_time, status_code, error = await run_check(monitor, client)
            if status == MonitorStatus.UP.value:
                break
            if attempt < monitor.retries - 1:
                await asyncio.sleep(2)

    async with async_session() as db:
        check = MonitorCheck(
            monitor_id=monitor.id,
            status=status,
            response_time_ms=resp_time,
            status_code=status_code,
            error_message=error,
        )
        db.add(check)

        old_status = monitor.current_status
        result = await db.execute(select(Monitor).where(Monitor.id == monitor.id))
        mon = result.scalar_one_or_none()
        if mon:
            mon.current_status = status
            mon.last_checked_at = datetime.utcnow()

            # State change detection
            if old_status != status and old_status != MonitorStatus.UNKNOWN.value:
                logger.info(f"Monitor {mon.name} state change: {old_status} -> {status}")
                # Auto-create incident on DOWN
                if status == MonitorStatus.DOWN.value:
                    incident = Incident(
                        user_id=mon.user_id,
                        monitor_id=mon.id,
                        title=f"{mon.name} is down",
                        description=error,
                        is_auto=True,
                    )
                    db.add(incident)

                # Auto-resolve on recovery
                if old_status == MonitorStatus.DOWN.value and status == MonitorStatus.UP.value:
                    res = await db.execute(
                        select(Incident).where(
                            Incident.monitor_id == mon.id,
                            Incident.is_auto == True,
                            Incident.resolved_at == None,
                        )
                    )
                    for inc in res.scalars():
                        inc.status = "resolved"
                        inc.resolved_at = datetime.utcnow()

                # Send alerts
                alert_res = await db.execute(
                    select(AlertChannel).where(
                        AlertChannel.user_id == mon.user_id,
                        AlertChannel.is_active == True,
                    )
                )
                for channel in alert_res.scalars():
                    if status == MonitorStatus.DOWN.value and channel.alert_on_down:
                        await dispatch_alert(channel, mon, status, error)
                    elif status == MonitorStatus.UP.value and old_status == MonitorStatus.DOWN.value and channel.alert_on_recovery:
                        await dispatch_alert(channel, mon, status, error)
                    elif status == MonitorStatus.DEGRADED.value and channel.alert_on_ssl_expiry:
                        await dispatch_alert(channel, mon, status, error)

        await db.commit()


async def run_scheduler():
    """Main scheduler loop - checks monitors based on their intervals."""
    logger.info("Monitor scheduler started")
    while True:
        try:
            async with async_session() as db:
                now = datetime.utcnow()
                result = await db.execute(select(Monitor))
                monitors = result.scalars().all()
                tasks = []
                for mon in monitors:
                    if mon.last_checked_at is None or (
                        now - mon.last_checked_at
                    ).total_seconds() >= mon.interval_seconds:
                        tasks.append(check_monitor(mon))
                if tasks:
                    await asyncio.gather(*tasks, return_exceptions=True)
        except Exception as e:
            logger.error(f"Scheduler error: {e}")
        await asyncio.sleep(10)  # Check every 10s which monitors need running
