# ════════════════════════════════════════════════════════════
#  app/routers/schedules_router.py
# ════════════════════════════════════════════════════════════
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from ..database import get_db
from ..models.db_models import Schedule, License
from ..services.auth_service import get_current_license

schedules_router = APIRouter(tags=["Schedules"])


class ScheduleIn(BaseModel):
    id:           str
    device_id:    str
    start_time:   str
    end_time:     str
    auto_stealth: bool = False
    days_of_week: list[int] = [1, 2, 3, 4, 5]


class ScheduleOut(BaseModel):
    id:           str
    device_id:    str
    start_time:   str
    end_time:     str
    auto_stealth: bool
    days_of_week: list[int]
    model_config = {"from_attributes": True}


@schedules_router.get("/schedules", response_model=list[ScheduleOut])
async def list_schedules(
    current: License = Depends(get_current_license),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Schedule).where(Schedule.license_id == current.id)
    )
    rows = result.scalars().all()
    return [
        ScheduleOut(
            id=s.id, device_id=s.device_id,
            start_time=s.start_time, end_time=s.end_time,
            auto_stealth=s.auto_stealth,
            days_of_week=[int(d) for d in s.days_of_week.split(",") if d],
        )
        for s in rows
    ]


@schedules_router.post("/schedules", response_model=ScheduleOut, status_code=201)
async def save_schedule(
    body: ScheduleIn,
    current: License = Depends(get_current_license),
    db: AsyncSession = Depends(get_db),
):
    # Upsert by id
    result = await db.execute(
        select(Schedule).where(Schedule.id == body.id,
                               Schedule.license_id == current.id)
    )
    sched = result.scalar_one_or_none()
    days_str = ",".join(str(d) for d in sorted(body.days_of_week))

    if sched:
        sched.start_time   = body.start_time
        sched.end_time     = body.end_time
        sched.auto_stealth = body.auto_stealth
        sched.days_of_week = days_str
    else:
        sched = Schedule(
            id=body.id, device_id=body.device_id,
            license_id=current.id,
            start_time=body.start_time, end_time=body.end_time,
            auto_stealth=body.auto_stealth, days_of_week=days_str,
        )
        db.add(sched)

    await db.flush()
    return ScheduleOut(
        id=sched.id, device_id=sched.device_id,
        start_time=sched.start_time, end_time=sched.end_time,
        auto_stealth=sched.auto_stealth,
        days_of_week=[int(d) for d in sched.days_of_week.split(",") if d],
    )


@schedules_router.delete("/schedules/{schedule_id}", status_code=204)
async def delete_schedule(
    schedule_id: str,
    current: License = Depends(get_current_license),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Schedule).where(Schedule.id == schedule_id,
                               Schedule.license_id == current.id)
    )
    sched = result.scalar_one_or_none()
    if not sched:
        raise HTTPException(status_code=404, detail="الجدول غير موجود")
    await db.delete(sched)


# ════════════════════════════════════════════════════════════
#  app/routers/stats_router.py
# ════════════════════════════════════════════════════════════
from fastapi import APIRouter as _APIRouter
from pydantic import BaseModel as _BM
import random as _r

stats_router = _APIRouter(tags=["Stats"])


class TrafficOut(_BM):
    upload_mbps:   float
    download_mbps: float


@stats_router.get("/stats/traffic", response_model=TrafficOut)
async def get_traffic(
    current: License = Depends(get_current_license),
    db: AsyncSession = Depends(get_db),
):
    """
    In a real deployment this reads from the router via SNMP/API.
    Here we return the latest snapshot from the DB, or 0 if none.
    """
    from sqlalchemy import desc
    from ..models.db_models import TrafficSnapshot
    result = await db.execute(
        select(TrafficSnapshot)
        .where(TrafficSnapshot.license_id == current.id)
        .order_by(desc(TrafficSnapshot.recorded_at))
        .limit(1)
    )
    snap = result.scalar_one_or_none()
    if snap:
        return TrafficOut(
            upload_mbps=snap.upload_mbps,
            download_mbps=snap.download_mbps,
        )
    return TrafficOut(upload_mbps=0.0, download_mbps=0.0)


# ════════════════════════════════════════════════════════════
#  app/routers/admin_router.py  — Developer Console API
# ════════════════════════════════════════════════════════════
from datetime import datetime as _dt, timedelta as _td, timezone as _tz
from fastapi import APIRouter as _AR, Depends as _D, HTTPException as _HE
from pydantic import BaseModel as _Base
from sqlalchemy.ext.asyncio import AsyncSession as _AS
from sqlalchemy import select as _sel, func as _func
from ..database import get_db as _gdb
from ..models.db_models import (
    License as _Lic, LicenseType as _LT, LicenseStatus as _LS,
    Device as _Dev, AdminUser as _AU
)
from ..services.auth_service import (
    create_access_token as _cat, get_admin_user as _gau,
    hash_password as _hp, verify_password as _vp, generate_license_code as _glc
)

admin_router = _AR(prefix="/admin", tags=["Admin"])


# ── Admin login ───────────────────────────────────────────────
class AdminLogin(_Base):
    username: str
    password: str


@admin_router.post("/login")
async def admin_login(body: AdminLogin, db: _AS = _D(_gdb)):
    from ..config import settings
    # Check hardcoded admin or DB admin
    if (body.username == settings.ADMIN_USERNAME and
            body.password == settings.ADMIN_PASSWORD):
        token = _cat({"sub": body.username, "role": "admin"},
                     expires_minutes=60 * 24)
        return {"token": token}

    result = await db.execute(_sel(_AU).where(_AU.username == body.username))
    admin  = result.scalar_one_or_none()
    if not admin or not _vp(body.password, admin.password_hash):
        raise _HE(status_code=401, detail="بيانات الدخول غير صحيحة")

    admin.last_login = _dt.now(_tz.utc)
    token = _cat({"sub": admin.username, "role": "admin"}, expires_minutes=60*24)
    return {"token": token}


# ── Overview stats ────────────────────────────────────────────
@admin_router.get("/overview")
async def overview(
    _: str = _D(_gau),
    db: _AS = _D(_gdb),
):
    from ..config import settings
    active_count = await db.scalar(
        _sel(_func.count(_Lic.id)).where(_Lic.status == _LS.active))
    device_count = await db.scalar(_sel(_func.count(_Dev.id)))
    blocked_count = await db.scalar(
        _sel(_func.count(_Dev.id)).where(_Dev.status == 'blocked'))

    return {
        "active_licenses": active_count or 0,
        "total_devices":   device_count or 0,
        "blocked_devices": blocked_count or 0,
        "kill_switch":     settings.KILL_SWITCH_ACTIVE,
    }


# ── List licenses ─────────────────────────────────────────────
@admin_router.get("/licenses")
async def list_licenses(
    _: str = _D(_gau),
    db: _AS = _D(_gdb),
):
    result = await db.execute(_sel(_Lic).order_by(_Lic.created_at.desc()))
    lics = result.scalars().all()
    return [
        {
            "id":           l.id,
            "code":         l.code,
            "type":         l.type.value,
            "status":       l.status.value,
            "owner_name":   l.owner_name,
            "device_id":    l.device_id,
            "created_at":   l.created_at,
            "activated_at": l.activated_at,
            "expires_at":   l.expires_at,
            "last_seen":    l.last_seen,
        }
        for l in lics
    ]


# ── Generate license ──────────────────────────────────────────
class GenerateLicBody(_Base):
    type:       str = "annual"
    owner_name: str | None = None
    count:      int = 1


@admin_router.post("/licenses/generate")
async def generate_licenses(
    body: GenerateLicBody,
    _: str = _D(_gau),
    db: _AS = _D(_gdb),
):
    if body.count < 1 or body.count > 50:
        raise _HE(status_code=422, detail="العدد بين 1 و 50")

    try:
        lic_type = _LT(body.type)
    except ValueError:
        raise _HE(status_code=422, detail=f"نوع غير صالح: {body.type}")

    codes = []
    for _ in range(body.count):
        code = _glc()
        lic  = _Lic(code=code, type=lic_type,
                    status=_LS.inactive, owner_name=body.owner_name)
        db.add(lic)
        codes.append(code)

    await db.flush()
    return {"generated": codes, "count": len(codes)}


# ── Revoke license ────────────────────────────────────────────
@admin_router.delete("/licenses/{license_id}")
async def revoke_license(
    license_id: str,
    _: str = _D(_gau),
    db: _AS = _D(_gdb),
):
    result = await db.execute(_sel(_Lic).where(_Lic.id == license_id))
    lic = result.scalar_one_or_none()
    if not lic:
        raise _HE(status_code=404, detail="الترخيص غير موجود")
    lic.status     = _LS.revoked
    lic.revoked_at = _dt.now(_tz.utc)
    return {"detail": "تم إلغاء الترخيص"}


# ── List customers (licenses with devices) ────────────────────
@admin_router.get("/customers")
async def list_customers(
    _: str = _D(_gau),
    db: _AS = _D(_gdb),
):
    from sqlalchemy.orm import selectinload
    result = await db.execute(
        _sel(_Lic).options(selectinload(_Lic.devices))
                  .where(_Lic.device_id.is_not(None))
                  .order_by(_Lic.activated_at.desc())
    )
    lics = result.scalars().all()
    return [
        {
            "license_id":  l.id,
            "code":        l.code,
            "type":        l.type.value,
            "status":      l.status.value,
            "owner_name":  l.owner_name,
            "expires_at":  l.expires_at,
            "last_seen":   l.last_seen,
            "devices": [
                {
                    "id":          d.id,
                    "name":        d.name,
                    "mac":         d.mac,
                    "ip":          d.ip,
                    "status":      d.status.value,
                    "device_type": d.device_type,
                }
                for d in l.devices
            ],
        }
        for l in lics
    ]


# ── Kill switch ───────────────────────────────────────────────
class KillSwitchBody(_Base):
    activate: bool


@admin_router.post("/kill-switch")
async def kill_switch(
    body: KillSwitchBody,
    _: str = _D(_gau),
):
    """Toggles the kill switch. Requires server restart to take effect
    (or use env reload). For immediate effect, write to DB/Redis."""
    import os
    # In production: write to Redis/DB and read in middleware
    # Here we update the env var for current process
    os.environ["KILL_SWITCH_ACTIVE"] = str(body.activate).lower()
    return {"kill_switch_active": body.activate,
            "detail": "Kill switch " + ("مُفعَّل" if body.activate else "مُلغى")}


# ── Send notification (stub — integrate FCM here) ─────────────
class NotifBody(_Base):
    title:   str
    message: str
    target:  str = "all"   # all | active | expired | license_id


@admin_router.post("/notify")
async def send_notification(
    body: NotifBody,
    _: str = _D(_gau),
    db: _AS = _D(_gdb),
):
    """
    Integrate Firebase Admin SDK here:
        from firebase_admin import messaging
        msg = messaging.Message(...)
        messaging.send(msg)
    """
    return {
        "detail": f"تم إرسال الإشعار للمستهدفين: {body.target}",
        "title":   body.title,
    }
