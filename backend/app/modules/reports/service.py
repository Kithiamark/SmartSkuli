from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import TenantContext
from app.modules.academics.models import Term
from app.modules.catering.service import list_food_budgets, list_inventory_items
from app.modules.finance.service import list_invoices
from app.modules.grading.knec_export import KNEC_SBA_HEADERS, export_knec_sba_compliance
from app.modules.public_site.models import SystemAuditLog
from app.modules.reports.exporters import render_tabular_export
from app.modules.staff.service import list_staff_profiles
from app.modules.students.lifecycle_service import export_kemis_learners
from app.modules.students.models import DisciplineRecord, Student, StudentAttendance

SUPPORTED_DOMAINS = (
    "attendance",
    "knec",
    "kemis",
    "nemis",  # Backward-compatible alias for KEMIS
    "finance",
    "catering",
    "staff",
    "discipline",
)


async def _log_export_audit(
    db: AsyncSession, ctx: TenantContext, domain: str, fmt: str, row_count: int | None = None
) -> None:
    db.add(
        SystemAuditLog(
            school_id=ctx.school.id,
            actor_user_id=ctx.user.id,
            actor_name=ctx.user.full_name,
            action=f"export.{domain}",
            resource_type="compliance_report",
            details_json={"domain": domain, "format": fmt, "row_count": row_count},
        )
    )
    await db.flush()


async def export_domain_report(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    domain: str,
    fmt: str,
    term_id: UUID | None = None,
) -> tuple[str, str, bytes]:
    dom = domain.lower().strip()
    if dom not in SUPPORTED_DOMAINS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported report domain '{domain}'. Valid: {', '.join(SUPPORTED_DOMAINS)}",
        )

    if dom in {"kemis", "nemis"}:
        if fmt in {"csv", "xlsx"}:
            filename, media_type, content = await export_kemis_learners(db, ctx, fmt=fmt)
            await _log_export_audit(db, ctx, "kemis", fmt)
            return filename, media_type, content
        students = list(
            (
                await db.execute(
                    select(Student)
                    .where(Student.school_id == ctx.school.id)
                    .order_by(Student.admission_number.asc())
                )
            )
            .scalars()
            .all()
        )
        headers = [
            "KEMIS UPI",
            "Adm No",
            "Birth Cert",
            "KNEC No",
            "Learner Name",
            "Gender",
            "County",
            "Type",
            "Status",
        ]
        rows = [
            [
                s.nemis_upi or "",
                s.admission_number,
                s.birth_certificate_number or "",
                s.knec_assessment_number or "",
                s.full_name,
                s.gender,
                s.county_of_birth or "",
                s.boarding_status,
                s.status,
            ]
            for s in students
        ]
        await _log_export_audit(db, ctx, "kemis", fmt, len(rows))
        return render_tabular_export(
            school_name=ctx.school.name,
            school_slug=ctx.school.slug,
            domain="kemis",
            title="KEMIS Learner Registry",
            headers=headers,
            rows=rows,
            fmt=fmt,
        )

    if dom == "knec":
        resolved_term_id = term_id
        if resolved_term_id is None:
            t = (
                (
                    await db.execute(
                        select(Term)
                        .where(Term.school_id == ctx.school.id)
                        .order_by(Term.is_current.desc(), Term.start_date.desc())
                    )
                )
                .scalars()
                .first()
            )
            if t is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="No academic term found for KNEC export",
                )
            resolved_term_id = t.id
        if fmt in {"csv", "xlsx"}:
            filename, media_type, content = await export_knec_sba_compliance(
                db, ctx, term_id=resolved_term_id, fmt=fmt
            )
            await _log_export_audit(db, ctx, dom, fmt)
            return filename, media_type, content
        # Parse CSV rows to render KNEC PDF cleanly
        _, _, csv_bytes = await export_knec_sba_compliance(
            db, ctx, term_id=resolved_term_id, fmt="csv"
        )
        import csv as _csv
        import io as _io

        reader = list(_csv.reader(_io.StringIO(csv_bytes.decode("utf-8"))))
        headers = reader[0] if reader else KNEC_SBA_HEADERS
        rows = reader[1:] if len(reader) > 1 else []
        # Keep top 8 columns legible in landscape PDF
        pdf_headers = headers[:8] + [headers[9], headers[10]] if len(headers) > 10 else headers
        pdf_rows = [r[:8] + [r[9], r[10]] for r in rows] if len(headers) > 10 else rows
        await _log_export_audit(db, ctx, dom, fmt, len(rows))
        return render_tabular_export(
            school_name=ctx.school.name,
            school_slug=ctx.school.slug,
            domain="knec",
            title="KNEC CBA / SBA Compliance Report",
            headers=pdf_headers,
            rows=pdf_rows,
            fmt=fmt,
        )

    if dom == "attendance":
        att_rows = (
            await db.execute(
                select(StudentAttendance, Student)
                .select_from(StudentAttendance)
                .join(Student, Student.id == StudentAttendance.student_id)
                .where(StudentAttendance.school_id == ctx.school.id)
                .order_by(StudentAttendance.attendance_date.desc(), Student.admission_number.asc())
            )
        ).all()
        headers = ["Date", "Adm No", "Learner Name", "Boarding", "Status", "Remarks"]
        rows = [
            [
                a.attendance_date.isoformat(),
                st.admission_number,
                st.full_name,
                st.boarding_status,
                a.status,
                a.remarks or "",
            ]
            for a, st in att_rows
        ]
        title = "Student Attendance Register"
    elif dom == "finance":
        invoices = await list_invoices(db, ctx, term_id=term_id)
        headers = [
            "Invoice #",
            "Adm No",
            "Learner",
            "Type",
            "Tuition",
            "Boarding",
            "Transport",
            "Total Billed",
            "Paid",
            "Balance",
            "Status",
        ]
        rows = [
            [
                i.invoice_number,
                i.admission_number,
                i.student_name,
                i.boarding_status,
                f"{i.tuition_and_core_amount:.2f}",
                f"{i.boarding_amount:.2f}",
                f"{i.transport_amount:.2f}",
                f"{i.total_billed:.2f}",
                f"{i.total_paid:.2f}",
                f"{i.balance:.2f}",
                i.status.value,
            ]
            for i in invoices
        ]
        title = "Fee Balances & Arrears Report"
    elif dom == "catering":
        items = await list_inventory_items(db, ctx.school.id)
        budgets = await list_food_budgets(db, ctx.school.id)
        headers = [
            "Record Type",
            "Item / Budget Name",
            "Category / Term",
            "Stock / Allocated",
            "Unit / Spent",
            "Reorder / Remaining",
            "Status / Value",
        ]
        rows = [
            [
                "Budget",
                b.title,
                b.term_name or "School-Wide",
                f"KES {b.allocated_amount:.2f}",
                f"KES {b.spent_amount:.2f}",
                f"KES {b.remaining_amount:.2f}",
                f"{b.utilization_percent}% used",
            ]
            for b in budgets
        ] + [
            [
                "Inventory",
                it.name,
                it.category.value,
                f"{it.current_stock}",
                it.unit,
                f"{it.reorder_level}",
                "LOW STOCK" if it.is_low_stock else f"KES {it.estimated_stock_value:.2f}",
            ]
            for it in items
        ]
        title = "Whole-School Food Budget & Stock Inventory"
    elif dom == "staff":
        profiles = await list_staff_profiles(db, ctx.school.id)
        headers = [
            "Staff #",
            "Full Name",
            "Category",
            "Role",
            "Department",
            "TSC No",
            "Terms",
            "Job Group",
            "Insurance",
        ]
        rows = [
            [
                p.staff_number or "",
                p.full_name,
                p.staff_category.value,
                p.role.value,
                p.department or "",
                p.tsc_number or "",
                p.tsc_employment_terms or "",
                p.job_group or "",
                p.insurance_provider or "",
            ]
            for p in profiles
        ]
        title = "Staff HR & TSC Registry"
    else:  # discipline
        disc_rows = (
            await db.execute(
                select(DisciplineRecord, Student)
                .select_from(DisciplineRecord)
                .join(Student, Student.id == DisciplineRecord.student_id)
                .where(DisciplineRecord.school_id == ctx.school.id)
                .order_by(DisciplineRecord.incident_date.desc())
            )
        ).all()
        headers = [
            "Date",
            "Adm No",
            "Learner",
            "Category",
            "Severity",
            "Title",
            "Approval",
            "Resolution",
        ]
        rows = [
            [
                d.incident_date.isoformat(),
                st.admission_number,
                st.full_name,
                d.category,
                d.severity,
                d.title,
                d.approval_status,
                d.resolution_status,
            ]
            for d, st in disc_rows
        ]
        title = "Discipline, Suspensions & Expulsions Register"

    await _log_export_audit(db, ctx, dom, fmt, len(rows))
    return render_tabular_export(
        school_name=ctx.school.name,
        school_slug=ctx.school.slug,
        domain=dom,
        title=title,
        headers=headers,
        rows=rows,
        fmt=fmt,
    )
