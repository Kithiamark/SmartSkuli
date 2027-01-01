from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import TenantContext, get_tenant_context, require_school_roles
from app.core.rbac import SchoolRole
from app.modules.notifications.models import Notification, WhatsAppMessageLog
from app.modules.notifications.schemas import (
    NotificationFeedOut,
    NotificationOut,
    WhatsAppLogOut,
)

router = APIRouter(prefix="/notifications", tags=["Notifications (Tenant-Scoped)"])


@router.get("", response_model=NotificationFeedOut)
async def list_my_notifications(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
    unread_only: Annotated[bool, Query()] = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> NotificationFeedOut:
    """Return the authenticated user's in-app notifications for the active school."""
    unread_count = (
        await db.execute(
            select(func.count(Notification.id)).where(
                Notification.school_id == ctx.school.id,
                Notification.recipient_user_id == ctx.user.id,
                Notification.is_read.is_(False),
            )
        )
    ).scalar_one()

    stmt = select(Notification).where(
        Notification.school_id == ctx.school.id,
        Notification.recipient_user_id == ctx.user.id,
    )
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))

    items = list(
        (await db.execute(stmt.order_by(Notification.created_at.desc()).limit(limit)))
        .scalars()
        .all()
    )
    return NotificationFeedOut(
        unread_count=unread_count,
        items=[NotificationOut.model_validate(item) for item in items],
    )


@router.patch("/{notification_id}/read", response_model=NotificationOut)
async def mark_notification_read(
    notification_id: UUID,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> NotificationOut:
    notif = (
        await db.execute(
            select(Notification).where(
                Notification.id == notification_id,
                Notification.school_id == ctx.school.id,
                Notification.recipient_user_id == ctx.user.id,
            )
        )
    ).scalar_one_or_none()
    if notif is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")
    if not notif.is_read:
        notif.is_read = True
        notif.read_at = datetime.now(UTC)
        await db.flush()
    return NotificationOut.model_validate(notif)


@router.post("/read-all", status_code=status.HTTP_204_NO_CONTENT)
async def mark_all_notifications_read(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    await db.execute(
        update(Notification)
        .where(
            Notification.school_id == ctx.school.id,
            Notification.recipient_user_id == ctx.user.id,
            Notification.is_read.is_(False),
        )
        .values(is_read=True, read_at=datetime.now(UTC))
    )


@router.get("/whatsapp-logs", response_model=list[WhatsAppLogOut])
async def list_whatsapp_logs(
    ctx: Annotated[
        TenantContext,
        Depends(
            require_school_roles(
                SchoolRole.SCHOOL_ADMIN,
                SchoolRole.PRINCIPAL,
                SchoolRole.SENIOR_TEACHER,
                SchoolRole.BURSAR,
                SchoolRole.TEACHER,
            )
        ),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 40,
) -> list[WhatsAppLogOut]:
    """List outbound WhatsApp alerts & notices sent by this school (sandbox or live)."""
    rows = list(
        (
            await db.execute(
                select(WhatsAppMessageLog)
                .where(WhatsAppMessageLog.school_id == ctx.school.id)
                .order_by(WhatsAppMessageLog.created_at.desc())
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    return [WhatsAppLogOut.model_validate(r) for r in rows]
