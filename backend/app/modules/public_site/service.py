from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import set_postgres_rls_context
from app.core.dependencies import TenantContext
from app.modules.academics.models import GradeLevel, Subject
from app.modules.cocurricular.models import CoCurricularEvent
from app.modules.public_site.models import (
    AdmissionsInquiry,
    InquiryStatus,
    SchoolPublicSite,
    SiteTemplateKey,
    SystemAuditLog,
)
from app.modules.public_site.schemas import (
    AdmissionsInquiryCreate,
    AdmissionsInquiryOut,
    CustomPublicRoute,
    InquiryStatusUpdate,
    PublicEventPreview,
    PublicSchoolSiteOut,
    SiteSettingsOut,
    SiteSettingsUpsert,
    SystemAuditLogOut,
)
from app.modules.schools.models import School

DEFAULT_CUSTOM_ROUTES = [
    {
        "slug": "admissions",
        "title": "Admissions & Enrollment",
        "nav_label": "Admissions",
        "body_markdown": (
            "We welcome applications across all grades for both Day and Boarding learners. "
            "Submit the admissions inquiry form below to book a campus tour."
        ),
        "show_live_events": False,
        "show_live_academics": False,
        "show_inquiry_form": True,
    },
    {
        "slug": "academics",
        "title": "CBC / CBE Academic Programs",
        "nav_label": "Academics",
        "body_markdown": (
            "Our curriculum nurtures core competencies, STEM innovation, languages, and holistic "
            "character development aligned with KICD & KNEC standards."
        ),
        "show_live_events": False,
        "show_live_academics": True,
        "show_inquiry_form": False,
    },
    {
        "slug": "events",
        "title": "Sports, Games & School Events",
        "nav_label": "Events",
        "body_markdown": (
            "Upcoming KSSSA sports fixtures, music/drama festivals, and parent open days."
        ),
        "show_live_events": True,
        "show_live_academics": False,
        "show_inquiry_form": False,
    },
]


def _site_to_out(school: School, site: SchoolPublicSite | None) -> SiteSettingsOut:
    raw_routes = (
        site.custom_routes_json if (site and site.custom_routes_json) else DEFAULT_CUSTOM_ROUTES
    )
    return SiteSettingsOut(
        school_id=school.id,
        school_name=school.name,
        school_slug=school.slug,
        curriculum_preset=school.curriculum_preset,
        template_key=SiteTemplateKey(site.template_key) if site else SiteTemplateKey.MODERN_ORANGE,
        is_published=site.is_published if site else True,
        tagline=(
            site.tagline
            if site and site.tagline
            else f"Excellence in {school.curriculum_preset.upper()} Education"
        ),
        hero_headline=(
            site.hero_headline if site and site.hero_headline else f"Welcome to {school.name}"
        ),
        hero_subheadline=(
            site.hero_subheadline
            if site and site.hero_subheadline
            else (
                "Nurturing confident, skilled, and compassionate Kenyan learners "
                "through competency-based education."
            )
        ),
        about_text=site.about_text if site else None,
        mission_text=site.mission_text if site else None,
        vision_text=site.vision_text if site else None,
        admissions_info=site.admissions_info if site else None,
        contact_email=site.contact_email if site else None,
        contact_phone=site.contact_phone if site else None,
        physical_address=site.physical_address if site else None,
        accent_color=site.accent_color if site else "#EA580C",
        custom_routes=[CustomPublicRoute(**r) for r in raw_routes],
    )


async def get_site_settings(db: AsyncSession, ctx: TenantContext) -> SiteSettingsOut:
    site = (
        await db.execute(
            select(SchoolPublicSite).where(SchoolPublicSite.school_id == ctx.school.id)
        )
    ).scalar_one_or_none()
    return _site_to_out(ctx.school, site)


async def upsert_site_settings(
    db: AsyncSession, ctx: TenantContext, payload: SiteSettingsUpsert
) -> SiteSettingsOut:
    # Ensure unique custom slugs
    seen_slugs: set[str] = set()
    for r in payload.custom_routes:
        if r.slug in seen_slugs:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Duplicate custom route slug '/{r.slug}'",
            )
        seen_slugs.add(r.slug)

    site = (
        await db.execute(
            select(SchoolPublicSite).where(SchoolPublicSite.school_id == ctx.school.id)
        )
    ).scalar_one_or_none()
    if site is None:
        site = SchoolPublicSite(school_id=ctx.school.id)
        db.add(site)

    site.template_key = payload.template_key.value
    site.is_published = payload.is_published
    site.tagline = payload.tagline.strip() if payload.tagline else None
    site.hero_headline = payload.hero_headline.strip() if payload.hero_headline else None
    site.hero_subheadline = payload.hero_subheadline.strip() if payload.hero_subheadline else None
    site.about_text = payload.about_text.strip() if payload.about_text else None
    site.mission_text = payload.mission_text.strip() if payload.mission_text else None
    site.vision_text = payload.vision_text.strip() if payload.vision_text else None
    site.admissions_info = payload.admissions_info.strip() if payload.admissions_info else None
    site.contact_email = payload.contact_email.strip() if payload.contact_email else None
    site.contact_phone = payload.contact_phone.strip() if payload.contact_phone else None
    site.physical_address = payload.physical_address.strip() if payload.physical_address else None
    site.accent_color = payload.accent_color.strip() or "#EA580C"
    site.custom_routes_json = [r.model_dump() for r in payload.custom_routes]

    db.add(
        SystemAuditLog(
            school_id=ctx.school.id,
            actor_user_id=ctx.user.id,
            actor_name=ctx.user.full_name,
            action="site.update_settings",
            resource_type="school_public_site",
            details_json={
                "template_key": site.template_key,
                "custom_routes": [r.slug for r in payload.custom_routes],
            },
        )
    )
    await db.flush()
    return _site_to_out(ctx.school, site)


async def get_public_school_site(
    db: AsyncSession, school_slug: str | None = None
) -> PublicSchoolSiteOut:
    """Unauthenticated public endpoint returning school marketing site + live backend data."""
    if school_slug:
        school = (
            await db.execute(
                select(School).where(
                    School.slug == school_slug.strip().lower(), School.is_active.is_(True)
                )
            )
        ).scalar_one_or_none()
    else:
        school = (
            (
                await db.execute(
                    select(School)
                    .where(School.is_active.is_(True))
                    .order_by(School.created_at.asc())
                )
            )
            .scalars()
            .first()
        )
    if school is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="School site not found")

    # Bind PostgreSQL RLS context to this public school before reading tenant tables
    await set_postgres_rls_context(db, school_id=school.id, bypass_for_platform_admin=False)

    site = (
        await db.execute(select(SchoolPublicSite).where(SchoolPublicSite.school_id == school.id))
    ).scalar_one_or_none()
    if site is not None and not site.is_published:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="School website is not published"
        )

    grades = list(
        (
            await db.execute(
                select(GradeLevel.name)
                .where(GradeLevel.school_id == school.id, GradeLevel.is_active.is_(True))
                .order_by(GradeLevel.level_order.asc())
            )
        )
        .scalars()
        .all()
    )
    subjects = list(
        (
            await db.execute(
                select(Subject.name)
                .where(Subject.school_id == school.id, Subject.is_active.is_(True))
                .order_by(Subject.name.asc())
            )
        )
        .scalars()
        .all()
    )
    events = list(
        (
            await db.execute(
                select(CoCurricularEvent)
                .where(CoCurricularEvent.school_id == school.id)
                .order_by(CoCurricularEvent.event_date.desc())
                .limit(8)
            )
        )
        .scalars()
        .all()
    )

    base = _site_to_out(school, site)
    return PublicSchoolSiteOut(
        **base.model_dump(),
        grade_levels=grades,
        subjects=subjects,
        upcoming_events=[
            PublicEventPreview(
                title=e.title,
                category=e.category,
                event_date=e.event_date.isoformat(),
                venue=e.venue,
                competition_level=e.competition_level,
            )
            for e in events
        ],
    )


async def submit_public_inquiry(
    db: AsyncSession, school_slug: str, payload: AdmissionsInquiryCreate
) -> AdmissionsInquiryOut:
    school = (
        await db.execute(
            select(School).where(
                School.slug == school_slug.strip().lower(), School.is_active.is_(True)
            )
        )
    ).scalar_one_or_none()
    if school is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="School not found")

    await set_postgres_rls_context(db, school_id=school.id, bypass_for_platform_admin=False)
    inq = AdmissionsInquiry(
        school_id=school.id,
        parent_name=payload.parent_name.strip(),
        parent_phone=payload.parent_phone.strip(),
        parent_email=payload.parent_email.strip() if payload.parent_email else None,
        learner_name=payload.learner_name.strip(),
        target_grade=payload.target_grade.strip() if payload.target_grade else None,
        boarding_preference=payload.boarding_preference,
        message=payload.message.strip() if payload.message else None,
        status=InquiryStatus.NEW.value,
    )
    db.add(inq)
    await db.flush()
    return AdmissionsInquiryOut(
        id=inq.id,
        parent_name=inq.parent_name,
        parent_phone=inq.parent_phone,
        parent_email=inq.parent_email,
        learner_name=inq.learner_name,
        target_grade=inq.target_grade,
        boarding_preference=inq.boarding_preference,
        message=inq.message,
        status=InquiryStatus(inq.status),
        created_at=inq.created_at,
    )


async def list_admissions_inquiries(
    db: AsyncSession, school_id: UUID
) -> list[AdmissionsInquiryOut]:
    rows = list(
        (
            await db.execute(
                select(AdmissionsInquiry)
                .where(AdmissionsInquiry.school_id == school_id)
                .order_by(AdmissionsInquiry.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return [
        AdmissionsInquiryOut(
            id=inq.id,
            parent_name=inq.parent_name,
            parent_phone=inq.parent_phone,
            parent_email=inq.parent_email,
            learner_name=inq.learner_name,
            target_grade=inq.target_grade,
            boarding_preference=inq.boarding_preference,
            message=inq.message,
            status=InquiryStatus(inq.status),
            created_at=inq.created_at,
        )
        for inq in rows
    ]


async def update_inquiry_status(
    db: AsyncSession, school_id: UUID, inquiry_id: UUID, payload: InquiryStatusUpdate
) -> AdmissionsInquiryOut:
    inq = (
        await db.execute(
            select(AdmissionsInquiry).where(
                AdmissionsInquiry.school_id == school_id, AdmissionsInquiry.id == inquiry_id
            )
        )
    ).scalar_one_or_none()
    if inq is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inquiry not found")
    inq.status = payload.status.value
    await db.flush()
    return AdmissionsInquiryOut(
        id=inq.id,
        parent_name=inq.parent_name,
        parent_phone=inq.parent_phone,
        parent_email=inq.parent_email,
        learner_name=inq.learner_name,
        target_grade=inq.target_grade,
        boarding_preference=inq.boarding_preference,
        message=inq.message,
        status=InquiryStatus(inq.status),
        created_at=inq.created_at,
    )


async def list_system_audit_logs(db: AsyncSession, school_id: UUID) -> list[SystemAuditLogOut]:
    rows = list(
        (
            await db.execute(
                select(SystemAuditLog)
                .where(SystemAuditLog.school_id == school_id)
                .order_by(SystemAuditLog.created_at.desc())
                .limit(100)
            )
        )
        .scalars()
        .all()
    )
    return [
        SystemAuditLogOut(
            id=r.id,
            actor_name=r.actor_name,
            action=r.action,
            resource_type=r.resource_type,
            resource_id=r.resource_id,
            details_json=r.details_json or {},
            created_at=r.created_at,
        )
        for r in rows
    ]
