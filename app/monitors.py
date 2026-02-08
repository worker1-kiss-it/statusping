import json
import logging
from datetime import datetime, timedelta
from fastapi import APIRouter, Request, Depends, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.auth import require_user
from app.models import Monitor, MonitorCheck, MonitorType, MonitorStatus, Incident, User, PlanTier, PLAN_LIMITS, AlertChannel

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request, user: User = Depends(require_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Monitor).where(Monitor.user_id == user.id).order_by(Monitor.name))
    monitors = result.scalars().all()
    return request.app.state.templates.TemplateResponse(
        "dashboard.html", {"request": request, "user": user, "monitors": monitors}
    )


@router.get("/monitors/new", response_class=HTMLResponse)
async def monitor_form(request: Request, user: User = Depends(require_user)):
    return request.app.state.templates.TemplateResponse(
        "monitor_form.html", {"request": request, "user": user, "monitor": None, "edit": False}
    )


@router.get("/monitors/{monitor_id}/edit", response_class=HTMLResponse)
async def monitor_edit_form(request: Request, monitor_id: int, user: User = Depends(require_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Monitor).where(Monitor.id == monitor_id, Monitor.user_id == user.id))
    monitor = result.scalar_one_or_none()
    if not monitor:
        raise HTTPException(404)
    return request.app.state.templates.TemplateResponse(
        "monitor_form.html", {"request": request, "user": user, "monitor": monitor, "edit": True}
    )


@router.post("/monitors/create")
async def create_monitor(
    request: Request,
    user: User = Depends(require_user),
    db: AsyncSession = Depends(get_db),
    name: str = Form(...),
    monitor_type: str = Form("http"),
    url: str = Form(""),
    host: str = Form(""),
    port: int = Form(None),
    method: str = Form("GET"),
    headers_json: str = Form(""),
    body: str = Form(""),
    keyword: str = Form(""),
    keyword_should_contain: bool = Form(True),
    json_path: str = Form(""),
    json_expected: str = Form(""),
    expected_status_code: int = Form(None),
    interval_seconds: int = Form(300),
    retries: int = Form(1),
    timeout_seconds: int = Form(30),
    category: str = Form("Website"),
    is_public: bool = Form(True),
):
    plan = PlanTier(user.plan)
    limits = PLAN_LIMITS[plan]
    count_result = await db.execute(select(func.count(Monitor.id)).where(Monitor.user_id == user.id))
    count = count_result.scalar()
    if count >= limits["monitors"]:
        raise HTTPException(400, "Monitor limit reached for your plan")
    if interval_seconds < limits["min_interval"]:
        interval_seconds = limits["min_interval"]
    retries = max(1, min(3, retries))
    monitor = Monitor(
        user_id=user.id, name=name, monitor_type=monitor_type, url=url or None,
        host=host or None, port=port, method=method,
        headers_json=headers_json if headers_json.strip() else None,
        body=body or None, keyword=keyword or None,
        keyword_should_contain=keyword_should_contain,
        json_path=json_path or None, json_expected=json_expected or None,
        expected_status_code=expected_status_code,
        interval_seconds=interval_seconds, retries=retries,
        timeout_seconds=timeout_seconds, category=category, is_public=is_public,
    )
    db.add(monitor)
    await db.commit()
    return RedirectResponse("/dashboard", status_code=303)


@router.post("/monitors/{monitor_id}/update")
async def update_monitor(
    request: Request, monitor_id: int,
    user: User = Depends(require_user),
    db: AsyncSession = Depends(get_db),
    name: str = Form(...),
    monitor_type: str = Form("http"),
    url: str = Form(""),
    host: str = Form(""),
    port: int = Form(None),
    method: str = Form("GET"),
    headers_json: str = Form(""),
    body: str = Form(""),
    keyword: str = Form(""),
    keyword_should_contain: bool = Form(True),
    json_path: str = Form(""),
    json_expected: str = Form(""),
    expected_status_code: int = Form(None),
    interval_seconds: int = Form(300),
    retries: int = Form(1),
    timeout_seconds: int = Form(30),
    category: str = Form("Website"),
    is_public: bool = Form(True),
):
    result = await db.execute(select(Monitor).where(Monitor.id == monitor_id, Monitor.user_id == user.id))
    monitor = result.scalar_one_or_none()
    if not monitor:
        raise HTTPException(404)
    plan = PlanTier(user.plan)
    limits = PLAN_LIMITS[plan]
    if interval_seconds < limits["min_interval"]:
        interval_seconds = limits["min_interval"]
    for attr, val in {
        "name": name, "monitor_type": monitor_type, "url": url or None,
        "host": host or None, "port": port, "method": method,
        "headers_json": headers_json if headers_json.strip() else None,
        "body": body or None, "keyword": keyword or None,
        "keyword_should_contain": keyword_should_contain,
        "json_path": json_path or None, "json_expected": json_expected or None,
        "expected_status_code": expected_status_code,
        "interval_seconds": interval_seconds, "retries": max(1, min(3, retries)),
        "timeout_seconds": timeout_seconds, "category": category, "is_public": is_public,
    }.items():
        setattr(monitor, attr, val)
    await db.commit()
    return RedirectResponse("/dashboard", status_code=303)


@router.post("/monitors/{monitor_id}/delete")
async def delete_monitor(monitor_id: int, user: User = Depends(require_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Monitor).where(Monitor.id == monitor_id, Monitor.user_id == user.id))
    monitor = result.scalar_one_or_none()
    if not monitor:
        raise HTTPException(404)
    await db.delete(monitor)
    await db.commit()
    return RedirectResponse("/dashboard", status_code=303)


@router.get("/monitors/{monitor_id}", response_class=HTMLResponse)
async def monitor_detail(request: Request, monitor_id: int, user: User = Depends(require_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Monitor).where(Monitor.id == monitor_id, Monitor.user_id == user.id))
    monitor = result.scalar_one_or_none()
    if not monitor:
        raise HTTPException(404)
    # Last 100 checks
    checks_result = await db.execute(
        select(MonitorCheck).where(MonitorCheck.monitor_id == monitor.id)
        .order_by(MonitorCheck.created_at.desc()).limit(100)
    )
    checks = checks_result.scalars().all()
    # 90-day uptime
    ninety_days_ago = datetime.utcnow() - timedelta(days=90)
    uptime_result = await db.execute(
        select(func.count(MonitorCheck.id)).where(
            MonitorCheck.monitor_id == monitor.id,
            MonitorCheck.created_at >= ninety_days_ago,
        )
    )
    total_checks = uptime_result.scalar() or 0
    up_result = await db.execute(
        select(func.count(MonitorCheck.id)).where(
            MonitorCheck.monitor_id == monitor.id,
            MonitorCheck.created_at >= ninety_days_ago,
            MonitorCheck.status == MonitorStatus.UP.value,
        )
    )
    up_checks = up_result.scalar() or 0
    uptime_pct = (up_checks / total_checks * 100) if total_checks > 0 else 0
    # Incidents
    inc_result = await db.execute(
        select(Incident).where(Incident.monitor_id == monitor.id).order_by(Incident.created_at.desc()).limit(20)
    )
    incidents = inc_result.scalars().all()
    return request.app.state.templates.TemplateResponse(
        "monitor_detail.html",
        {"request": request, "user": user, "monitor": monitor, "checks": checks,
         "uptime_pct": round(uptime_pct, 2), "incidents": incidents},
    )


@router.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request, user: User = Depends(require_user), db: AsyncSession = Depends(get_db)):
    channels_result = await db.execute(select(AlertChannel).where(AlertChannel.user_id == user.id))
    channels = channels_result.scalars().all()
    return request.app.state.templates.TemplateResponse(
        "settings.html", {"request": request, "user": user, "channels": channels}
    )


@router.post("/settings/alert-channel")
async def add_alert_channel(
    request: Request,
    user: User = Depends(require_user),
    db: AsyncSession = Depends(get_db),
    channel_type: str = Form(...),
    config_value: str = Form(...),
    alert_on_down: bool = Form(True),
    alert_on_recovery: bool = Form(True),
    alert_on_ssl_expiry: bool = Form(False),
):
    if channel_type == "email":
        config = {"email": config_value}
    elif channel_type == "telegram":
        config = {"chat_id": config_value}
    elif channel_type == "webhook":
        config = {"url": config_value}
    else:
        raise HTTPException(400, "Invalid channel type")
    ch = AlertChannel(
        user_id=user.id, channel_type=channel_type,
        config_json=json.dumps(config),
        alert_on_down=alert_on_down, alert_on_recovery=alert_on_recovery,
        alert_on_ssl_expiry=alert_on_ssl_expiry,
    )
    db.add(ch)
    await db.commit()
    return RedirectResponse("/settings", status_code=303)


@router.post("/settings/alert-channel/{channel_id}/delete")
async def delete_alert_channel(channel_id: int, user: User = Depends(require_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(AlertChannel).where(AlertChannel.id == channel_id, AlertChannel.user_id == user.id))
    ch = result.scalar_one_or_none()
    if ch:
        await db.delete(ch)
        await db.commit()
    return RedirectResponse("/settings", status_code=303)


@router.post("/settings/status-page")
async def update_status_page(
    request: Request,
    user: User = Depends(require_user),
    db: AsyncSession = Depends(get_db),
    slug: str = Form(...),
    title: str = Form("Status"),
):
    existing = await db.execute(select(User).where(User.status_page_slug == slug, User.id != user.id))
    if existing.scalar_one_or_none():
        raise HTTPException(400, "Slug already taken")
    result = await db.execute(select(User).where(User.id == user.id))
    u = result.scalar_one()
    u.status_page_slug = slug
    u.status_page_title = title
    await db.commit()
    return RedirectResponse("/settings", status_code=303)


@router.post("/incidents/create")
async def create_incident(
    request: Request,
    user: User = Depends(require_user),
    db: AsyncSession = Depends(get_db),
    title: str = Form(...),
    description: str = Form(""),
    monitor_id: int = Form(None),
):
    incident = Incident(user_id=user.id, monitor_id=monitor_id or None, title=title, description=description or None)
    db.add(incident)
    await db.commit()
    return RedirectResponse("/dashboard", status_code=303)


@router.post("/incidents/{incident_id}/resolve")
async def resolve_incident(incident_id: int, user: User = Depends(require_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Incident).where(Incident.id == incident_id, Incident.user_id == user.id))
    inc = result.scalar_one_or_none()
    if inc:
        inc.status = "resolved"
        inc.resolved_at = datetime.utcnow()
        await db.commit()
    return RedirectResponse("/dashboard", status_code=303)
