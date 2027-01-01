from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import require_platform_admin
from app.core.rbac import SchoolRole
from app.core.security import hash_password, is_blocked_seed_password
from app.modules.academics.presets import bootstrap_curriculum_preset
from app.modules.auth.models import PlatformSupportGrant, SchoolMembership, User
from app.modules.platform.schemas import (
    OnboardSchoolRequest,
    OnboardSchoolResponse,
    SupportAccessGrantCreate,
    SupportAccessGrantOut,
)
from app.modules.public_site.models import SystemAuditLog
from app.modules.schools.models import School
from app.modules.schools.schemas import SchoolOut

router = APIRouter(prefix="/platform", tags=["Platform SuperAdmin"])


@router.get("/schools", response_model=list[SchoolOut])
async def list_all_schools(
    _: Annotated[User, Depends(require_platform_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[SchoolOut]:
    """List every school registered on SmartSkuli (Platform SuperAdmin only)."""
    result = await db.execute(select(School).order_by(School.created_at.desc()))
    schools = result.scalars().all()
    return [SchoolOut.model_validate(school) for school in schools]


@router.post("/schools", response_model=OnboardSchoolResponse, status_code=status.HTTP_201_CREATED)
async def onboard_school(
    payload: OnboardSchoolRequest,
    _: Annotated[User, Depends(require_platform_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OnboardSchoolResponse:
    """
    Onboard a new school tenant onto SmartSkuli.
    Optionally creates (or links) the school's initial School Admin in the same transaction.
    """
    existing = (
        await db.execute(select(School).where(School.slug == payload.slug))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A school with slug '{payload.slug}' already exists",
        )

    school = School(
        name=payload.name.strip(),
        slug=payload.slug.strip().lower(),
        curriculum_preset=payload.curriculum_preset.value,
        timezone=payload.timezone.strip(),
        settings={},
        is_active=True,
    )
    db.add(school)
    await db.flush()

    if payload.auto_bootstrap_academics:
        await bootstrap_curriculum_preset(db, school)

    admin_email: str | None = None
    if payload.initial_admin is not None:
        if is_blocked_seed_password(payload.initial_admin.password):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Default development/seed passwords are not allowed in production",
            )
        normalized_email = payload.initial_admin.email.strip().lower()
        admin_user = (
            await db.execute(select(User).where(User.email == normalized_email))
        ).scalar_one_or_none()

        if admin_user is None:
            admin_user = User(
                email=normalized_email,
                phone=payload.initial_admin.phone.strip() if payload.initial_admin.phone else None,
                full_name=payload.initial_admin.full_name.strip(),
                password_hash=hash_password(payload.initial_admin.password),
                is_platform_admin=False,
                is_active=True,
            )
            db.add(admin_user)
            await db.flush()

        db.add(
            SchoolMembership(
                school_id=school.id,
                user_id=admin_user.id,
                role=SchoolRole.SCHOOL_ADMIN.value,
                is_active=True,
            )
        )
        await db.flush()
        admin_email = admin_user.email

    return OnboardSchoolResponse(
        school=SchoolOut.model_validate(school),
        admin_email=admin_email,
    )


@router.post(
    "/support-access",
    response_model=SupportAccessGrantOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_support_access_grant(
    payload: SupportAccessGrantCreate,
    admin_user: Annotated[User, Depends(require_platform_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SupportAccessGrantOut:
    """Request logged, time-limited support access to inspect a specific school's data."""
    school = (
        await db.execute(select(School).where(School.id == payload.school_id))
    ).scalar_one_or_none()
    if school is None or not school.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="School not found")

    now = datetime.now(UTC)
    expires_at = now + timedelta(minutes=payload.duration_minutes)
    grant = PlatformSupportGrant(
        school_id=school.id,
        platform_admin_user_id=admin_user.id,
        reason=payload.reason.strip(),
        expires_at=expires_at,
    )
    db.add(grant)
    db.add(
        SystemAuditLog(
            school_id=school.id,
            actor_user_id=admin_user.id,
            actor_name=admin_user.full_name,
            action="platform_support_access_granted",
            resource_type="platform_support_grant",
            resource_id=str(grant.id),
            details_json={
                "reason": payload.reason.strip(),
                "duration_minutes": payload.duration_minutes,
                "expires_at": expires_at.isoformat(),
            },
        )
    )
    await db.flush()
    return SupportAccessGrantOut(
        id=grant.id,
        school_id=school.id,
        school_name=school.name,
        platform_admin_user_id=admin_user.id,
        platform_admin_name=admin_user.full_name,
        reason=grant.reason,
        expires_at=grant.expires_at,
        revoked_at=grant.revoked_at,
        is_active=True,
        created_at=grant.created_at,
    )


@router.get("/support-access", response_model=list[SupportAccessGrantOut])
async def list_support_access_grants(
    _: Annotated[User, Depends(require_platform_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[SupportAccessGrantOut]:
    """List logged Platform Admin support access grants across schools."""
    rows = (
        await db.execute(
            select(PlatformSupportGrant, School.name, User.full_name)
            .join(School, PlatformSupportGrant.school_id == School.id)
            .join(User, PlatformSupportGrant.platform_admin_user_id == User.id)
            .order_by(PlatformSupportGrant.created_at.desc())
            .limit(100)
        )
    ).all()
    now = datetime.now(UTC)
    return [
        SupportAccessGrantOut(
            id=g.id,
            school_id=g.school_id,
            school_name=s_name,
            platform_admin_user_id=g.platform_admin_user_id,
            platform_admin_name=u_name,
            reason=g.reason,
            expires_at=g.expires_at,
            revoked_at=g.revoked_at,
            is_active=g.revoked_at is None
            and (g.expires_at.replace(tzinfo=UTC) if g.expires_at.tzinfo is None else g.expires_at)
            > now,
            created_at=g.created_at,
        )
        for g, s_name, u_name in rows
    ]


@router.delete("/support-access/{grant_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_support_access_grant(
    grant_id: UUID,
    admin_user: Annotated[User, Depends(require_platform_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    grant = (
        await db.execute(select(PlatformSupportGrant).where(PlatformSupportGrant.id == grant_id))
    ).scalar_one_or_none()
    if grant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Support grant not found")
    grant.revoked_at = datetime.now(UTC)
    db.add(
        SystemAuditLog(
            school_id=grant.school_id,
            actor_user_id=admin_user.id,
            actor_name=admin_user.full_name,
            action="platform_support_access_revoked",
            resource_type="platform_support_grant",
            resource_id=str(grant.id),
            details_json={},
        )
    )
    await db.flush()
