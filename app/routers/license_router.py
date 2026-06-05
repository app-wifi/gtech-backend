"""
License Router
POST /api/v1/licenses/verify   — التحقق من الكود وتفعيله
GET  /api/v1/licenses/status   — فحص الحالة (كل تشغيل)
POST /api/v1/licenses/generate — توليد أكواد جديدة (أدمن فقط)
POST /api/v1/licenses/kill     — تدمير عن بعد (أدمن فقط)
"""
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from ..database import get_db
from ..models.db_models import License, LicenseStatus, LicenseType
from ..services.auth_service import (
    create_access_token, get_current_license,
    get_admin_user, generate_license_code,
)

router = APIRouter(tags=["License"])


# ── Schemas ───────────────────────────────────────────────────
class VerifyRequest(BaseModel):
    code:      str
    device_id: str


class LicenseOut(BaseModel):
    is_active:        bool
    type:             str
    expires_at:       datetime | None = None
    trial_hours_left: int             = -1
    owner_name:       str | None      = None


class VerifyResponse(BaseModel):
    token:   str
    license: LicenseOut
    message: str = "تم التفعيل بنجاح"


class GenerateRequest(BaseModel):
    type:       str       = "annual"
    owner_name: str | None = None
    count:      int       = 1


class KillRequest(BaseModel):
    code:   str | None = None   # None = kill ALL
    reason: str        = "Kill Switch"


# ═══════════════════════════════════════════════════════════
#  PUBLIC  — /licenses/verify
# ═══════════════════════════════════════════════════════════
@router.post("/licenses/verify", response_model=VerifyResponse)
async def verify_license(
    body: VerifyRequest,
    db:   AsyncSession = Depends(get_db),
):
    code = body.code.strip().upper()
    res  = await db.execute(select(License).where(License.code == code))
    lic  = res.scalar_one_or_none()

    if not lic:
        raise HTTPException(404, "كود التفعيل غير صحيح")

    if lic.status == LicenseStatus.revoked:
        raise HTTPException(403, "هذا الترخيص تم إلغاؤه من قِبل المطور")

    # Device binding — يمنع مشاركة الكود
    if lic.device_id and lic.device_id != body.device_id:
        raise HTTPException(409,
            "هذا الكود مرتبط بجهاز آخر — تواصل مع G-TECH Solutions")

    now = datetime.now(timezone.utc)

    # First activation
    if lic.status == LicenseStatus.inactive:
        lic.status       = LicenseStatus.active
        lic.activated_at = now
        lic.device_id    = body.device_id
        if lic.type == LicenseType.annual:
            lic.expires_at = now + timedelta(days=365)
        elif lic.type == LicenseType.trial:
            lic.expires_at = now + timedelta(hours=72)
        # lifetime: no expiry

    if not lic.is_valid():
        raise HTTPException(402,
            "انتهت صلاحية الترخيص — تواصل مع علاء غبن لتجديده")

    lic.last_seen = now
    token = create_access_token({"sub": lic.id, "lic_type": lic.type.value})

    return VerifyResponse(
        token=token,
        license=LicenseOut(
            is_active        = True,
            type             = lic.type.value,
            expires_at       = lic.expires_at,
            trial_hours_left = lic.trial_hours_left,
            owner_name       = lic.owner_name,
        ),
    )


# ═══════════════════════════════════════════════════════════
#  PROTECTED — /licenses/status
# ═══════════════════════════════════════════════════════════
@router.get("/licenses/status", response_model=LicenseOut)
async def license_status(
    current: License = Depends(get_current_license),
):
    current.last_seen = datetime.now(timezone.utc)
    return LicenseOut(
        is_active        = current.is_valid(),
        type             = current.type.value,
        expires_at       = current.expires_at,
        trial_hours_left = current.trial_hours_left,
        owner_name       = current.owner_name,
    )


# ═══════════════════════════════════════════════════════════
#  ADMIN — /licenses/generate
# ═══════════════════════════════════════════════════════════
@router.post("/licenses/generate")
async def generate_licenses(
    body: GenerateRequest,
    _:   str            = Depends(get_admin_user),
    db:  AsyncSession   = Depends(get_db),
):
    if not 1 <= body.count <= 50:
        raise HTTPException(422, "العدد يجب أن يكون بين 1 و 50")

    try:
        lic_type = LicenseType(body.type)
    except ValueError:
        raise HTTPException(422, f"نوع غير صالح: {body.type}")

    codes = []
    for _ in range(body.count):
        code = generate_license_code()
        # Ensure unique
        while (await db.execute(
                select(License).where(License.code == code)
               )).scalar_one_or_none():
            code = generate_license_code()

        db.add(License(
            code=code, type=lic_type,
            status=LicenseStatus.inactive,
            owner_name=body.owner_name,
        ))
        codes.append(code)

    await db.flush()
    return {"generated": codes, "count": len(codes)}


# ═══════════════════════════════════════════════════════════
#  ADMIN — /licenses/kill  (تدمير عن بُعد)
# ═══════════════════════════════════════════════════════════
@router.post("/licenses/kill")
async def kill_license(
    body: KillRequest,
    _:   str          = Depends(get_admin_user),
    db:  AsyncSession = Depends(get_db),
):
    now = datetime.now(timezone.utc)

    if body.code:
        # Kill specific code
        res = await db.execute(
            select(License).where(License.code == body.code.strip().upper()))
        lic = res.scalar_one_or_none()
        if not lic:
            raise HTTPException(404, "الكود غير موجود")
        lic.status     = LicenseStatus.revoked
        lic.revoked_at = now
        return {"killed": 1, "code": lic.code, "detail": "تم إلغاء الترخيص"}
    else:
        # Kill ALL active licenses (Kill Switch)
        from sqlalchemy import update
        await db.execute(
            update(License)
            .where(License.status == LicenseStatus.active)
            .values(status=LicenseStatus.revoked, revoked_at=now)
        )
        return {"killed": "ALL", "detail": "تم تفعيل Kill Switch — جميع التراخيص ملغاة"}
