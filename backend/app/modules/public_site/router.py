from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    ADMIN_OR_HEADMASTER_ROLES,
    TenantContext,
    require_departments,
    require_school_roles,
)
from app.core.rbac import StaffDepartment
from app.modules.public_site.schemas import (
    AdmissionsInquiryCreate,
    AdmissionsInquiryOut,
    InquiryStatusUpdate,
    PublicSchoolSiteOut,
    SiteSettingsOut,
    SiteSettingsUpsert,
    SystemAuditLogOut,
)
from app.modules.public_site.service import (
    get_public_school_site,
    get_site_settings,
    list_admissions_inquiries,
    list_system_audit_logs,
    submit_public_inquiry,
    update_inquiry_status,
    upsert_site_settings,
)

router = APIRouter(tags=["School Marketing Front Page, Custom Routes & Audit Logs"])

AdminOrPrincipal = Annotated[
    TenantContext, Depends(require_school_roles(*ADMIN_OR_HEADMASTER_ROLES))
]
AdmissionsDesk = Annotated[
    TenantContext,
    Depends(
        require_departments(StaffDepartment.ADMINISTRATION, allow_roles=ADMIN_OR_HEADMASTER_ROLES)
    ),
]


# --- Unauthenticated Public School Website Endpoints ---


@router.get("/public/default-site", response_model=PublicSchoolSiteOut)
async def fetch_default_public_site(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PublicSchoolSiteOut:
    """Resolve the default published school front page (for root-level public routes)."""
    return await get_public_school_site(db, None)


@router.get("/public/{school_slug}", response_model=PublicSchoolSiteOut)
async def fetch_public_school_site(
    school_slug: str,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PublicSchoolSiteOut:
    """Unauthenticated public front page + custom routes + live academics/events data."""
    return await get_public_school_site(db, school_slug)


@router.post(
    "/public/{school_slug}/inquiries",
    response_model=AdmissionsInquiryOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_public_inquiry(
    school_slug: str,
    payload: AdmissionsInquiryCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AdmissionsInquiryOut:
    """Submit a prospective parent admissions inquiry from the school's public website."""
    return await submit_public_inquiry(db, school_slug, payload)


# --- Admin Template Selector, Custom Routes & System Audit Logs ---


@router.get("/site-settings", response_model=SiteSettingsOut)
async def fetch_site_settings(
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SiteSettingsOut:
    return await get_site_settings(db, ctx)


@router.put("/site-settings", response_model=SiteSettingsOut)
async def save_site_settings(
    payload: SiteSettingsUpsert,
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SiteSettingsOut:
    """Update marketing template, branding copy, and custom public routes (collision-guarded)."""
    return await upsert_site_settings(db, ctx, payload)


@router.get("/site-settings/inquiries", response_model=list[AdmissionsInquiryOut])
async def get_admissions_inquiries(
    ctx: AdmissionsDesk,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[AdmissionsInquiryOut]:
    return await list_admissions_inquiries(db, ctx.school.id)


@router.patch("/site-settings/inquiries/{inquiry_id}", response_model=AdmissionsInquiryOut)
async def set_inquiry_status(
    inquiry_id: UUID,
    payload: InquiryStatusUpdate,
    ctx: AdmissionsDesk,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AdmissionsInquiryOut:
    return await update_inquiry_status(db, ctx.school.id, inquiry_id, payload)


@router.get("/site-settings/audit-logs", response_model=list[SystemAuditLogOut])
async def get_system_audit_logs(
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[SystemAuditLogOut]:
    return await list_system_audit_logs(db, ctx.school.id)
