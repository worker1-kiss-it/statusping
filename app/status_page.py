import logging
from datetime import datetime, timedelta
from fastapi import APIRouter, Request, Depends, Form, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import User, Monitor, MonitorCheck, MonitorStatus, Incident, StatusSubscriber

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/status/{slug}", response_class=HTMLResponse)
async def status_page(request: Request, slug: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.status_page_slug == slug))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(404, "Status page not found")
    monitors_result = await db.execute(
        select(Monitor).where(Monitor.user_id == user.id, Monitor.is_public == True).order_by(Monitor.category, Monitor.name)
    )
    monitors = monitors_result.scalars().all()
    # Group by category
    categories = {}
    for m in monitors:
        cat = m.category or "Other"
        if cat not in categories:
            categories[cat] = []
        categories[cat].append(m)
    # 90-day uptime data per monitor
    ninety_days_ago = datetime.utcnow() - timedelta(days=90)
    uptime_data = {}
    for m in monitors:
        # Daily uptime for 90-day bar
        days = []
        for day_offset in range(89, -1, -1):
            day_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=day_offset)
            day_end = day_start + timedelta(days=1)
            total_r = await db.execute(
                select(func.count(MonitorCheck.id)).where(
                    MonitorCheck.monitor_id == m.id,
                    MonitorCheck.created_at >= day_start,
                    MonitorCheck.created_at < day_end,
                )
            )
            total = total_r.scalar() or 0
            up_r = await db.execute(
                select(func.count(MonitorCheck.id)).where(
                    MonitorCheck.monitor_id == m.id,
                    MonitorCheck.created_at >= day_start,
                    MonitorCheck.created_at < day_end,
                    MonitorCheck.status == MonitorStatus.UP.value,
                )
            )
            up = up_r.scalar() or 0
            pct = (up / total * 100) if total > 0 else -1  # -1 means no data
            days.append({"date": day_start.strftime("%Y-%m-%d"), "pct": pct})
        total_r2 = await db.execute(
            select(func.count(MonitorCheck.id)).where(
                MonitorCheck.monitor_id == m.id,
                MonitorCheck.created_at >= ninety_days_ago,
            )
        )
        total2 = total_r2.scalar() or 0
        up_r2 = await db.execute(
            select(func.count(MonitorCheck.id)).where(
                MonitorCheck.monitor_id == m.id,
                MonitorCheck.created_at >= ninety_days_ago,
                MonitorCheck.status == MonitorStatus.UP.value,
            )
        )
        up2 = up_r2.scalar() or 0
        uptime_data[m.id] = {
            "days": days,
            "overall": round((up2 / total2 * 100), 2) if total2 > 0 else 0,
        }
    # Recent incidents
    inc_result = await db.execute(
        select(Incident).where(Incident.user_id == user.id).order_by(Incident.created_at.desc()).limit(20)
    )
    incidents = inc_result.scalars().all()
    # Overall status
    all_up = all(m.current_status == MonitorStatus.UP.value for m in monitors) if monitors else True
    any_down = any(m.current_status == MonitorStatus.DOWN.value for m in monitors)
    overall = "operational" if all_up else "major_outage" if any_down else "degraded"
    return request.app.state.templates.TemplateResponse(
        "status_public.html",
        {
            "request": request, "page_user": user, "categories": categories,
            "uptime_data": uptime_data, "incidents": incidents, "overall": overall,
        },
    )


@router.post("/status/{slug}/subscribe")
async def subscribe(slug: str, email: str = Form(...), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.status_page_slug == slug))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(404)
    existing = await db.execute(
        select(StatusSubscriber).where(StatusSubscriber.user_id == user.id, StatusSubscriber.email == email)
    )
    if not existing.scalar_one_or_none():
        sub = StatusSubscriber(user_id=user.id, email=email)
        db.add(sub)
        await db.commit()
    from fastapi.responses import RedirectResponse
    return RedirectResponse(f"/status/{slug}?subscribed=1", status_code=303)
