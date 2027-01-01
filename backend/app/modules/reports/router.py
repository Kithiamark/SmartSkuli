from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    FINANCE_ROLES,
    SENIOR_ACADEMIC_ROLES,
    TenantContext,
    require_school_roles,
)
from app.core.rbac import SchoolRole
from app.modules.reports.service import export_domain_report

router = APIRouter(prefix="/reports", tags=["Reports & Compliance Export Center (Tenant-Scoped)"])

ReportUsers = Annotated[
    TenantContext,
    Depends(require_school_roles(*SENIOR_ACADEMIC_ROLES, *FINANCE_ROLES)),
]


@router.get("/export/{domain}")
async def download_compliance_report(
    domain: str,
    ctx: ReportUsers,
    db: Annotated[AsyncSession, Depends(get_db)],
    fmt: Annotated[str, Query(alias="format", pattern="^(csv|xlsx|pdf)$")] = "csv",
    term_id: Annotated[UUID | None, Query()] = None,
) -> Response:
    """
    Exportable CSV, Excel (.xlsx) & PDF compliance reports across:
    attendance, knec, nemis, finance, catering, staff, discipline.
    """
    dom = domain.lower().strip()
    if (
        not ctx.is_platform_override
        and ctx.role == SchoolRole.BURSAR
        and dom not in {"finance", "catering"}
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bursar export scope is limited to Finance and Food Budget/Catering reports",
        )
    if not ctx.is_platform_override and ctx.role == SchoolRole.SENIOR_TEACHER and dom == "finance":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Finance compliance reports are restricted to Bursar, Principal & School Admin",
        )

    filename, media_type, content = await export_domain_report(
        db, ctx, domain=dom, fmt=fmt, term_id=term_id
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
