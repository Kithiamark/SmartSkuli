from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db, set_postgres_rls_context
from app.core.rbac import SchoolRole, StaffDepartment, StaffDuty
from app.core.security import decode_access_token
from app.modules.auth.models import PlatformSupportGrant, SchoolMembership, User
from app.modules.schools.models import School

bearer_scheme = HTTPBearer(auto_error=False)

# Shared role groups for consistent granular RBAC across routers
HEADMASTER_ROLES = (SchoolRole.PRINCIPAL,)
ADMIN_OR_HEADMASTER_ROLES = (SchoolRole.SCHOOL_ADMIN, SchoolRole.PRINCIPAL)
SENIOR_ACADEMIC_ROLES = (
    SchoolRole.SCHOOL_ADMIN,
    SchoolRole.PRINCIPAL,
    SchoolRole.SENIOR_TEACHER,
)
TEACHING_STAFF_ROLES = (
    SchoolRole.SCHOOL_ADMIN,
    SchoolRole.PRINCIPAL,
    SchoolRole.SENIOR_TEACHER,
    SchoolRole.TEACHER,
)
FINANCE_ROLES = (SchoolRole.SCHOOL_ADMIN, SchoolRole.PRINCIPAL, SchoolRole.BURSAR)
ALL_STAFF_ROLES = (
    SchoolRole.SCHOOL_ADMIN,
    SchoolRole.PRINCIPAL,
    SchoolRole.SENIOR_TEACHER,
    SchoolRole.BURSAR,
    SchoolRole.LIBRARIAN,
    SchoolRole.TEACHER,
    SchoolRole.NON_TEACHING_STAFF,
)


@dataclass(slots=True)
class TenantContext:
    """Verified per-request tenant context injected into school-scoped endpoints."""

    user: User
    school: School
    role: SchoolRole
    membership: SchoolMembership | None
    department: str | None = None
    is_platform_override: bool = False
    extra_roles: frozenset[SchoolRole] = field(default_factory=frozenset)
    duties: frozenset[StaffDuty] = field(default_factory=frozenset)

    @property
    def all_roles(self) -> frozenset[SchoolRole]:
        return frozenset({self.role, *self.extra_roles})

    def has_role(self, *roles: SchoolRole) -> bool:
        return bool(self.all_roles.intersection(roles))

    def has_duty(self, *duties: StaffDuty) -> bool:
        return bool(self.duties.intersection(duties))


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = UUID(payload["sub"])
    except (jwt.PyJWTError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or inactive",
            headers={"WWW-Authenticate": "Bearer"},
        )
    # Allow user to read their own memberships under PostgreSQL RLS
    await set_postgres_rls_context(db, user_id=user.id, bypass_for_platform_admin=False)
    return user


async def require_platform_admin(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    if not user.is_platform_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform administrator access required",
        )
    await set_postgres_rls_context(db, bypass_for_platform_admin=True)
    return user


async def get_tenant_context(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    x_school_id: Annotated[str | None, Header(alias="X-School-Id")] = None,
) -> TenantContext:
    """
    Validates the active school from `X-School-Id`, checks user membership,
    and binds PostgreSQL Row-Level Security (`app.current_school_id`) to this transaction.
    """
    if not x_school_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="X-School-Id header is required for school-scoped endpoints",
        )

    try:
        school_uuid = UUID(x_school_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="X-School-Id header must be a valid UUID",
        ) from None

    school_res = await db.execute(select(School).where(School.id == school_uuid))
    school = school_res.scalar_one_or_none()
    if school is None or not school.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="School not found or inactive",
        )

    # Set PostgreSQL RLS context for this transaction BEFORE querying tenant-scoped tables
    await set_postgres_rls_context(
        db,
        school_id=school.id,
        user_id=user.id,
        bypass_for_platform_admin=False,
    )

    mem_res = await db.execute(
        select(SchoolMembership).where(
            SchoolMembership.school_id == school.id,
            SchoolMembership.user_id == user.id,
            SchoolMembership.is_active.is_(True),
        )
    )
    membership = mem_res.scalar_one_or_none()

    if membership is not None:
        valid_roles = {r.value for r in SchoolRole}
        valid_duties = {d.value for d in StaffDuty}
        extra_roles = frozenset(
            SchoolRole(r) for r in (membership.extra_roles_json or []) if r in valid_roles
        )
        duties = frozenset(
            StaffDuty(d) for d in (membership.duties_json or []) if d in valid_duties
        )
        return TenantContext(
            user=user,
            school=school,
            role=SchoolRole(membership.role),
            membership=membership,
            department=membership.department,
            is_platform_override=False,
            extra_roles=extra_roles,
            duties=duties,
        )

    if user.is_platform_admin:
        settings = get_settings()
        if settings.is_production or settings.require_platform_support_grant:
            now = datetime.now(UTC)
            grant = (
                (
                    await db.execute(
                        select(PlatformSupportGrant).where(
                            PlatformSupportGrant.school_id == school.id,
                            PlatformSupportGrant.platform_admin_user_id == user.id,
                            PlatformSupportGrant.revoked_at.is_(None),
                            PlatformSupportGrant.expires_at > now,
                        )
                    )
                )
                .scalars()
                .first()
            )
            if grant is None:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=(
                        "Platform administrators require an active, logged time-limited "
                        "support access grant to inspect school data"
                    ),
                )
        # Platform admins may inspect/manage a school while still scoped to its RLS boundary
        return TenantContext(
            user=user,
            school=school,
            role=SchoolRole.SCHOOL_ADMIN,
            membership=None,
            department=None,
            is_platform_override=True,
        )

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have access to the requested school",
    )


def require_school_roles(*allowed_roles: SchoolRole, allow_duties: tuple[StaffDuty, ...] = ()):
    """Enforce school-scoped RBAC across primary role, extra roles, and assignable duties."""

    allowed_set = set(allowed_roles)
    duty_set = set(allow_duties)

    async def _checker(
        ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    ) -> TenantContext:
        if (
            ctx.is_platform_override
            or bool(ctx.all_roles & allowed_set)
            or (duty_set and bool(ctx.duties & duty_set))
        ):
            return ctx
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions for this action in the selected school",
        )

    return _checker


def require_headmaster_only():
    """
    Exclusive Headmaster / Principal dependency (e.g. confidential staff complaints,
    fee waiver/reversal approvals).
    Intentionally does NOT allow `school_admin`, `senior_teacher`, or platform admins.
    """

    async def _checker(
        ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    ) -> TenantContext:
        if (
            ctx.role == SchoolRole.PRINCIPAL
            and not ctx.is_platform_override
            and not ctx.user.is_platform_admin
        ):
            return ctx
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Restricted exclusively to the School Headmaster / Principal",
        )

    return _checker


def require_complaint_reviewer():
    """
    Allows ONLY an actual School Principal or Board of Management Chair (never
    `school_admin` or `is_platform_admin`) to review confidential staff complaints.
    Individual complaint routing (principal vs bom_chair) is enforced in the service layer.
    """

    async def _checker(
        ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    ) -> TenantContext:
        if (
            ctx.role in {SchoolRole.PRINCIPAL, SchoolRole.BOM_CHAIR}
            and not ctx.is_platform_override
            and not ctx.user.is_platform_admin
        ):
            return ctx
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Restricted exclusively to the Headmaster or Board of Management Chair",
        )

    return _checker


def require_departments(
    *allowed_departments: StaffDepartment,
    allow_roles: tuple[SchoolRole, ...] = ADMIN_OR_HEADMASTER_ROLES,
    allow_duties: tuple[StaffDuty, ...] = (),
):
    """
    Allow privileged roles, assignable duties, OR Non-Teaching Staff assigned to one
    of the specified operational departments (catering, transport, boarding, clinic, etc.).
    """

    dept_values = {d.value for d in allowed_departments}
    role_set = set(allow_roles)
    duty_set = set(allow_duties)

    async def _checker(
        ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    ) -> TenantContext:
        if (
            ctx.is_platform_override
            or bool(ctx.all_roles & role_set)
            or (duty_set and bool(ctx.duties & duty_set))
        ):
            return ctx
        if ctx.has_role(SchoolRole.NON_TEACHING_STAFF) and ctx.department in dept_values:
            return ctx
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient role or department scope for this operational section",
        )

    return _checker
