"""
تهيئة قاعدة بيانات Neon وإنشاء أول مستخدم مطور
شغّل مرة واحدة — إما محلياً أو من Shell على Render:
  python scripts/init_db.py
"""
import asyncio, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.database import create_tables, AsyncSessionLocal
from app.models.db_models import AdminUser, License, LicenseType, LicenseStatus
from app.services.auth_service import hash_password, generate_license_code


async def init():
    print("🔧 اتصال بـ Neon PostgreSQL...")
    await create_tables()
    print("✅ الجداول جاهزة على Neon")

    async with AsyncSessionLocal() as db:
        from sqlalchemy import select

        # ── Admin user ────────────────────────────────────────
        res = await db.execute(
            select(AdminUser).where(AdminUser.username == "alaa_gtech"))
        if not res.scalar_one_or_none():
            db.add(AdminUser(
                username      = "alaa_gtech",
                password_hash = hash_password("G-TECH@2026!"),
            ))
            print("✅ حساب المطور: alaa_gtech / G-TECH@2026!")
        else:
            print("ℹ️  حساب المطور موجود")

        # ── Sample license codes ──────────────────────────────
        codes = []
        for lic_type, label in [
            (LicenseType.lifetime, "دائم  ♾️ "),
            (LicenseType.annual,   "سنوي  📅"),
            (LicenseType.trial,    "تجريبي ⏳"),
        ]:
            code = generate_license_code()
            db.add(License(
                code=code, type=lic_type,
                status=LicenseStatus.inactive,
                owner_name=f"TEST — {label}",
            ))
            codes.append((label, code))

        await db.commit()

    print("\n" + "═"*52)
    print("  🔑 أكواد تفعيل جاهزة للاختبار:")
    print("═"*52)
    for label, code in codes:
        print(f"  {label}  →  {code}")
    print("═"*52)
    print("\n  📌 الخطوات التالية:")
    print("  1. ارفع المشروع على GitHub")
    print("  2. أنشئ Web Service على Render")
    print("  3. أضف DATABASE_URL في Environment Variables")
    print("  4. شغّل هذا السكريبت من Shell على Render")
    print("  5. انسخ URL السيرفر → ضعه في Flutter\n")


if __name__ == "__main__":
    asyncio.run(init())
