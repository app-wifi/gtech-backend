from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from ..database import get_db
from ..models.db_models import Device, DeviceStatus, License, SignalStrength
from ..services.auth_service import get_current_license

router = APIRouter(tags=["Devices"])


# ── Schemas ───────────────────────────────────────────────────
class DeviceOut(BaseModel):
    id:            str
    name:          str
    ip:            str
    mac:           str
    status:        str
    signal:        str
    signal_dbm:    int
    device_type:   str | None
    connected_at:  datetime | None
    upload_speed:  float
    download_speed: float
    block_reason:  str | None
    blocked_at:    datetime | None
    schedule_id:   str | None = None

    model_config = {"from_attributes": True}


class SetStatusBody(BaseModel):
    status: str


class BlockBody(BaseModel):
    reason: str


class RegisterDeviceBody(BaseModel):
    name:        str
    ip:          str
    mac:         str
    device_type: str | None = None
    signal_dbm:  int = -60


# ── Helpers ───────────────────────────────────────────────────
def _signal_from_dbm(dbm: int) -> SignalStrength:
    if dbm >= -50: return SignalStrength.excellent
    if dbm >= -65: return SignalStrength.good
    if dbm >= -75: return SignalStrength.fair
    return SignalStrength.poor


# ── Routes ────────────────────────────────────────────────────
@router.get("/devices", response_model=list[DeviceOut])
async def list_devices(
    current: License = Depends(get_current_license),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Device).where(Device.license_id == current.id)
                      .order_by(Device.created_at)
    )
    return result.scalars().all()


@router.post("/devices", response_model=DeviceOut, status_code=201)
async def register_device(
    body: RegisterDeviceBody,
    current: License = Depends(get_current_license),
    db: AsyncSession = Depends(get_db),
):
    """Called when a new device appears on the network (from router scan)."""
    # Check if already exists by MAC
    result = await db.execute(
        select(Device).where(Device.mac == body.mac,
                             Device.license_id == current.id)
    )
    existing = result.scalar_one_or_none()
    if existing:
        # Update IP if changed
        existing.ip          = body.ip
        existing.signal_dbm  = body.signal_dbm
        existing.signal      = _signal_from_dbm(body.signal_dbm)
        existing.connected_at = datetime.now(timezone.utc)
        await db.flush()
        return existing

    device = Device(
        license_id   = current.id,
        name         = body.name,
        ip           = body.ip,
        mac          = body.mac,
        device_type  = body.device_type,
        signal_dbm   = body.signal_dbm,
        signal       = _signal_from_dbm(body.signal_dbm),
        connected_at = datetime.now(timezone.utc),
    )
    db.add(device)
    await db.flush()
    return device


@router.put("/devices/{device_id}/status", response_model=DeviceOut)
async def set_device_status(
    device_id: str,
    body: SetStatusBody,
    current: License = Depends(get_current_license),
    db: AsyncSession = Depends(get_db),
):
    device = await _get_device(device_id, current.id, db)
    try:
        device.status = DeviceStatus(body.status)
    except ValueError:
        raise HTTPException(status_code=422, detail=f"حالة غير صالحة: {body.status}")
    await db.flush()
    return device


@router.post("/stealth/enable", response_model=DeviceOut)
async def enable_stealth(
    body: dict,
    current: License = Depends(get_current_license),
    db: AsyncSession = Depends(get_db),
):
    device = await _get_device(body["device_id"], current.id, db)
    device.status = DeviceStatus.stealthMode
    await db.flush()
    # TODO: signal router via MQTT/webhook to drop packets for this MAC
    return device


@router.post("/stealth/disable", response_model=DeviceOut)
async def disable_stealth(
    body: dict,
    current: License = Depends(get_current_license),
    db: AsyncSession = Depends(get_db),
):
    device = await _get_device(body["device_id"], current.id, db)
    device.status = DeviceStatus.connected
    await db.flush()
    return device


@router.post("/devices/{device_id}/block", response_model=DeviceOut)
async def block_device(
    device_id: str,
    body: BlockBody,
    current: License = Depends(get_current_license),
    db: AsyncSession = Depends(get_db),
):
    device = await _get_device(device_id, current.id, db)
    device.status       = DeviceStatus.blocked
    device.block_reason = body.reason
    device.blocked_at   = datetime.now(timezone.utc)
    await db.flush()
    return device


@router.delete("/devices/{device_id}/block", response_model=DeviceOut)
async def unblock_device(
    device_id: str,
    current: License = Depends(get_current_license),
    db: AsyncSession = Depends(get_db),
):
    device = await _get_device(device_id, current.id, db)
    device.status       = DeviceStatus.disconnected
    device.block_reason = None
    device.blocked_at   = None
    await db.flush()
    return device


# ── Helper ────────────────────────────────────────────────────
async def _get_device(device_id: str, license_id: str, db: AsyncSession) -> Device:
    result = await db.execute(
        select(Device).where(Device.id == device_id,
                             Device.license_id == license_id)
    )
    device = result.scalar_one_or_none()
    if not device:
        raise HTTPException(status_code=404, detail="الجهاز غير موجود")
    return device
