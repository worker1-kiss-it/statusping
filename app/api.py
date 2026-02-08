import logging
from datetime import datetime, timedelta
from fastapi import APIRouter, Request, Depends, HTTPException, Header
from fastapi.responses import JSONResponse
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import User, Monitor, MonitorCheck, MonitorStatus, PlanTier

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api")


async def get_api_user(x_api_key: str = Header(None), db: AsyncSession = Depends(get_db)) -> User:
    if not x_api_key:
        raise HTTPException(401, "Missing X-API-Key header")
    result = await db.execute(select(User).where(User.api_key == x_api_key))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(401, "Invalid API key")
    if user.plan != PlanTier.PRO.value:
        raise HTTPException(403, "API access requires Pro plan")
    return user


@router.get("/monitors")
async def list_monitors(user: User = Depends(get_api_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Monitor).where(Monitor.user_id == user.id))
    monitors = result.scalars().all()
    return [{"id": m.id, "name": m.name, "type": m.monitor_type, "url": m.url,
             "status": m.current_status, "interval": m.interval_seconds} for m in monitors]


@router.post("/monitors")
async def create_monitor_api(request: Request, user: User = Depends(get_api_user), db: AsyncSession = Depends(get_db)):
    data = await request.json()
    monitor = Monitor(
        user_id=user.id,
        name=data.get("name", "Untitled"),
        monitor_type=data.get("type", "http"),
        url=data.get("url"),
        host=data.get("host"),
        port=data.get("port"),
        method=data.get("method", "GET"),
        interval_seconds=max(30, data.get("interval", 300)),
        retries=max(1, min(3, data.get("retries", 1))),
        category=data.get("category", "Website"),
    )
    db.add(monitor)
    await db.commit()
    await db.refresh(monitor)
    return {"id": monitor.id, "name": monitor.name, "status": monitor.current_status}


@router.get("/monitors/{monitor_id}/status")
async def monitor_status(monitor_id: int, user: User = Depends(get_api_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Monitor).where(Monitor.id == monitor_id, Monitor.user_id == user.id))
    monitor = result.scalar_one_or_none()
    if not monitor:
        raise HTTPException(404)
    return {"id": monitor.id, "name": monitor.name, "status": monitor.current_status,
            "last_checked": monitor.last_checked_at.isoformat() if monitor.last_checked_at else None}


@router.get("/monitors/{monitor_id}/history")
async def monitor_history(
    monitor_id: int, days: int = 7,
    user: User = Depends(get_api_user), db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Monitor).where(Monitor.id == monitor_id, Monitor.user_id == user.id))
    monitor = result.scalar_one_or_none()
    if not monitor:
        raise HTTPException(404)
    since = datetime.utcnow() - timedelta(days=min(90, days))
    checks_r = await db.execute(
        select(MonitorCheck).where(
            MonitorCheck.monitor_id == monitor.id, MonitorCheck.created_at >= since
        ).order_by(MonitorCheck.created_at.desc()).limit(1000)
    )
    checks = checks_r.scalars().all()
    total = len(checks)
    up = sum(1 for c in checks if c.status == MonitorStatus.UP.value)
    return {
        "monitor_id": monitor.id,
        "uptime_pct": round((up / total * 100), 2) if total else 0,
        "total_checks": total,
        "checks": [{"status": c.status, "response_time_ms": c.response_time_ms,
                     "status_code": c.status_code, "error": c.error_message,
                     "timestamp": c.created_at.isoformat()} for c in checks[:100]],
    }
