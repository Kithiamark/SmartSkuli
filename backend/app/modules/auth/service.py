import re
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, Response, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import set_postgres_rls_context
from app.core.rbac import CurriculumPreset, SchoolRole
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_refresh_token,
    is_blocked_seed_password,
    verify_password,
)
from app.modules.auth.models import RefreshToken, SchoolMembership, User
from app.modules.auth.schemas import AuthResponse, MembershipSummary, UserProfile
from app.modules.schools.models import School


def set_refresh_cookie(response: Response, raw_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=raw_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.refresh_token_expire_days * 24 * 60 * 60,
        path="/api/v1/auth",
    )


def clear_refresh_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=settings.refresh_cookie_name,
        path="/api/v1/auth",
    )


async def get_user_memberships(db: AsyncSession, user: User) -> list[MembershipSummary]:
    """Fetch all active school memberships for a user to populate the School Switcher."""
    await set_postgres_rls_context(
        db,
        user_id=user.id,
        bypass_for_platform_admin=user.is_platform_admin,
    )
    stmt = (
        select(SchoolMembership, School)
        .join(School, SchoolMembership.school_id == School.id)
        .where(
            SchoolMembership.user_id == user.id,
            SchoolMembership.is_active.is_(True),
            School.is_active.is_(True),
        )
        .order_by(School.name.asc())
    )
    rows = (await db.execute(stmt)).all()
    return [
        MembershipSummary(
            membership_id=membership.id,
            school_id=school.id,
            school_name=school.name,
            school_slug=school.slug,
            curriculum_preset=CurriculumPreset(school.curriculum_preset),
            role=SchoolRole(membership.role),
            extra_roles=[
                SchoolRole(r)
                for r in (membership.extra_roles_json or [])
                if r in {sr.value for sr in SchoolRole}
            ],
            duties=list(membership.duties_json or []),
            staff_number=membership.staff_number,
            department=membership.department,
        )
        for membership, school in rows
    ]


def _phone_lookup_variants(raw: str) -> list[str]:
    """Generate normalized phone lookup variants (handles Kenyan 07xx/01xx <-> +2547xx/+2541xx)."""
    compact = re.sub(r"[\s\-()]+", "", raw.strip())
    if not compact:
        return []
    variants = {compact}
    if compact.startswith("0") and len(compact) == 10 and compact[1:].isdigit():
        variants.add(f"+254{compact[1:]}")
        variants.add(f"254{compact[1:]}")
    elif compact.startswith("+254") and len(compact) == 13 and compact[4:].isdigit():
        variants.add(f"0{compact[4:]}")
        variants.add(compact[1:])
    elif compact.startswith("254") and len(compact) == 12 and compact.isdigit():
        variants.add(f"+{compact}")
        variants.add(f"0{compact[3:]}")
    return list(variants)


def _assert_not_student_only(user: User, memberships: list[MembershipSummary]) -> None:
    """Enforce school policy: students never sign in directly; parents access via phone/email."""
    if user.is_platform_admin:
        return
    if memberships and all(m.role == SchoolRole.STUDENT for m in memberships):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Students cannot sign in directly. Please use a linked parent/guardian "
                "phone number or email to view the student dashboard."
            ),
        )


async def _issue_session_tokens(
    db: AsyncSession,
    user: User,
    response: Response,
    user_agent: str | None = None,
) -> AuthResponse:
    memberships = await get_user_memberships(db, user)
    _assert_not_student_only(user, memberships)

    settings = get_settings()
    access_token = create_access_token(
        user_id=user.id,
        is_platform_admin=user.is_platform_admin,
    )
    raw_refresh, token_hash = generate_refresh_token()
    expires_at = datetime.now(UTC) + timedelta(days=settings.refresh_token_expire_days)

    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=expires_at,
            user_agent=(user_agent or "")[:255] or None,
        )
    )
    await db.flush()

    set_refresh_cookie(response, raw_refresh)
    return AuthResponse(
        access_token=access_token,
        user=UserProfile.model_validate(user),
        memberships=memberships,
    )


async def authenticate_user(
    db: AsyncSession,
    identifier: str,
    password: str,
    response: Response,
    user_agent: str | None = None,
) -> AuthResponse:
    raw = identifier.strip()
    if "@" in raw:
        stmt = select(User).where(User.email == raw.lower())
    else:
        variants = _phone_lookup_variants(raw)
        stmt = select(User).where(
            or_(
                User.phone.in_(variants),
                User.email == raw.lower(),
            )
        )
    result = await db.execute(stmt)
    user = result.scalars().first()

    if user is None or not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email/phone or password",
        )
    if is_blocked_seed_password(password):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Default development/seed passwords are blocked in production. Reset your password."
            ),
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Contact your school administrator.",
        )

    return await _issue_session_tokens(db, user, response, user_agent=user_agent)


async def rotate_refresh_token(
    db: AsyncSession,
    raw_refresh_token: str | None,
    response: Response,
    user_agent: str | None = None,
) -> AuthResponse:
    if not raw_refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing refresh token",
        )

    token_hash = hash_refresh_token(raw_refresh_token)
    res = await db.execute(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    stored = res.scalar_one_or_none()

    now = datetime.now(UTC)
    if stored is None or stored.revoked_at is not None:
        clear_refresh_cookie(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token is invalid or revoked",
        )

    stored_exp = (
        stored.expires_at.replace(tzinfo=UTC)
        if stored.expires_at.tzinfo is None
        else stored.expires_at
    )
    if stored_exp <= now:
        stored.revoked_at = now
        clear_refresh_cookie(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has expired",
        )

    user_res = await db.execute(select(User).where(User.id == stored.user_id))
    user = user_res.scalar_one_or_none()
    if user is None or not user.is_active:
        stored.revoked_at = now
        clear_refresh_cookie(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or inactive",
        )

    # Rotate: revoke the old refresh token and issue a brand-new pair
    stored.revoked_at = now
    return await _issue_session_tokens(db, user, response, user_agent=user_agent)


async def revoke_refresh_token(
    db: AsyncSession,
    raw_refresh_token: str | None,
    response: Response,
) -> None:
    clear_refresh_cookie(response)
    if not raw_refresh_token:
        return
    token_hash = hash_refresh_token(raw_refresh_token)
    res = await db.execute(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    stored = res.scalar_one_or_none()
    if stored is not None and stored.revoked_at is None:
        stored.revoked_at = datetime.now(UTC)
