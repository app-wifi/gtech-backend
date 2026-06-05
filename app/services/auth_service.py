from datetime import datetime, timedelta, timezone
from typing import Optional
import secrets
import string

from jose import JWTError, jwt
from passlib.context import CryptContext
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from ..config import settings
from ..database import get_db
from ..models.db_models import License, LicenseStatus

# ── Password hashing ──────────────────────────────────────────
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
bearer_scheme = HTTPBearer()


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


# ── JWT ───────────────────────────────────────────────────────
def create_access_token(data: dict, expires_minutes: int | None = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=expires_minutes or settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="رمز المصادقة غير صالح أو منتهي الصلاحية",
            headers={"WWW-Authenticate": "Bearer"},
        )


# ── License code generator ────────────────────────────────────
def generate_license_code() -> str:
    """Generates codes like: A3KX-9QBM-7TZF"""
    chars = string.ascii_uppercase + string.digits
    chars = chars.replace("O", "").replace("0", "").replace("I", "").replace("1", "")
    parts = ["".join(secrets.choice(chars) for _ in range(4)) for _ in range(3)]
    return "-".join(parts)


# ── Dependencies ──────────────────────────────────────────────
async def get_current_license(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> License:
    """Validates JWT and returns the associated License."""

    # Check kill switch first
    if settings.KILL_SWITCH_ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="النظام موقوف مؤقتاً. تواصل مع المطور.",
        )

    payload = decode_token(credentials.credentials)
    license_id: str | None = payload.get("sub")
    if not license_id:
        raise HTTPException(status_code=401, detail="رمز مصادقة غير صالح")

    result = await db.execute(select(License).where(License.id == license_id))
    license_ = result.scalar_one_or_none()

    if not license_:
        raise HTTPException(status_code=401, detail="الترخيص غير موجود")

    if not license_.is_valid():
        raise HTTPException(
            status_code=402,
            detail="انتهت صلاحية الترخيص. تواصل مع علاء غبن — G-TECH Solutions",
        )

    # Update last_seen
    license_.last_seen = datetime.now(timezone.utc)
    return license_


async def get_admin_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> str:
    """For developer console — validates admin JWT."""
    payload = decode_token(credentials.credentials)
    role = payload.get("role")
    if role != "admin":
        raise HTTPException(status_code=403, detail="صلاحيات المطور مطلوبة")
    return payload.get("sub", "")
