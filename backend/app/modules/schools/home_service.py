"""
Role-specific operational Home Screen aggregator (`GET /api/v1/schools/home`).
Tailors the Today action list and quick lists for each of the 14+ SmartSkuli profiles.
"""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import TenantContext
from app.core.rbac import SchoolRole, StaffDepartment
from app.modules.academics.calendar import evaluate_school_day
from app.modules.academics.models import GradeLevel, Stream, StreamSubject, Subject, Term
from app.modules.catering.models import (
    FoodBudget,
    FoodInventoryItem,
    FoodStockRequest,
    FoodStockRequestStatus,
    MealTimetableEntry,
)
from app.modules.cocurricular.models import KitIssueStatus, SportsKitIssue
from app.modules.communications.models import (
    ComplaintRecipient,
    ComplaintStatus,
    StaffComplaint,
    SupportStatus,
    SupportTicket,
)
from app.modules.finance.models import (
    FeeAdjustmentRequest,
    FeeAdjustmentStatus,
    FeePayment,
    PaymentStatus,
    SchoolPaymentConfig,
    StudentFeeInvoice,
)
from app.modules.public_site.models import AdmissionsInquiry, InquiryStatus, SchoolPublicSite
from app.modules.schools.schemas import RoleHomeItem, RoleHomeOut, RoleHomeRow
from app.modules.staff.models import DutyRota, LeaveStatus, StaffLeaveRequest
from app.modules.students.models import (
    AttendanceFlag,
    AttendanceFlagStatus,
    BoardingExeat,
    BoardingHouse,
    BoardingStatus,
    DisciplineApprovalStatus,
    DisciplineRecord,
    ExeatStatus,
    Student,
    StudentClinicVisit,
    StudentImmunization,
    StudentLifecycleEvent,
    StudentMedicalProfile,
    StudentStatus,
)
from app.modules.timetables.models import TimetableSlot
from app.modules.transport.models import StudentTransportAssignment, TransportRoute


def _today_local(tz_name: str | None):
    try:
        tz = ZoneInfo(tz_name or "Africa/Nairobi")
    except Exception:
        tz = ZoneInfo("Africa/Nairobi")
    return datetime.now(UTC).astimezone(tz).date()


async def build_role_home(db: AsyncSession, ctx: TenantContext) -> RoleHomeOut:
    sid = ctx.school.id
    today = _today_local(ctx.school.timezone)
    weekday = today.isoweekday()
    terms = list((await db.execute(select(Term).where(Term.school_id == sid))).scalars().all())
    cal = evaluate_school_day(today, terms)

    role = ctx.role
    dept = ctx.department

    # 1. BoM Chair
    if role == SchoolRole.BOM_CHAIR and not ctx.is_platform_override:
        open_bom = list(
            (
                await db.execute(
                    select(StaffComplaint)
                    .where(
                        StaffComplaint.school_id == sid,
                        StaffComplaint.recipient_role == ComplaintRecipient.BOM_CHAIR.value,
                        StaffComplaint.status.in_(
                            [ComplaintStatus.SUBMITTED.value, ComplaintStatus.UNDER_REVIEW.value]
                        ),
                    )
                    .order_by(StaffComplaint.created_at.desc())
                    .limit(8)
                )
            ).scalars()
        )
        return RoleHomeOut(
            profile_key="bom_chair",
            profile_label="Board of Management Chair",
            calendar_status_label=cal.status_label,
            is_school_day=cal.is_school_day,
            priorities=[
                RoleHomeItem(
                    label="Confidential escalations",
                    value=str(len(open_bom)),
                    sublabel="Open items routed to BoM Chair",
                    to="/communications",
                    attention=len(open_bom) > 0,
                )
            ],
            primary_list_title="BoM confidential inbox",
            primary_list_to="/communications",
            primary_list=[
                RoleHomeRow(
                    title=c.subject,
                    subtitle=f"{c.reference_code} · {c.category.replace('_', ' ')}",
                    meta=c.status.replace("_", " "),
                    to="/communications",
                )
                for c in open_bom
            ],
        )

    # 2. Bursar / Finance Officer
    if role == SchoolRole.BURSAR and not ctx.is_platform_override:
        invoices = list(
            (await db.execute(select(StudentFeeInvoice).where(StudentFeeInvoice.school_id == sid)))
            .scalars()
            .all()
        )
        collected = sum(float(i.total_paid) for i in invoices)
        arrears = sum(float(i.balance) for i in invoices)
        unmatched = list(
            (
                await db.execute(
                    select(FeePayment)
                    .where(
                        FeePayment.school_id == sid,
                        FeePayment.status == PaymentStatus.UNMATCHED.value,
                    )
                    .order_by(FeePayment.paid_at.desc())
                    .limit(6)
                )
            ).scalars()
        )
        pending_adj = (
            await db.execute(
                select(func.count(FeeAdjustmentRequest.id)).where(
                    FeeAdjustmentRequest.school_id == sid,
                    FeeAdjustmentRequest.status == FeeAdjustmentStatus.PENDING.value,
                )
            )
        ).scalar_one()
        budgets = list(
            (await db.execute(select(FoodBudget).where(FoodBudget.school_id == sid).limit(4)))
            .scalars()
            .all()
        )
        return RoleHomeOut(
            profile_key="bursar",
            profile_label="Bursar",
            calendar_status_label=cal.status_label,
            is_school_day=cal.is_school_day,
            priorities=[
                RoleHomeItem(
                    label="Collected",
                    value=f"KES {collected:,.0f}",
                    sublabel=f"{len(invoices)} term invoice(s)",
                    to="/finance",
                ),
                RoleHomeItem(
                    label="Fee arrears",
                    value=f"KES {arrears:,.0f}",
                    sublabel=f"{pending_adj} waiver/reversal awaiting Principal",
                    to="/finance",
                    attention=arrears > 0,
                ),
                RoleHomeItem(
                    label="Unmatched payments",
                    value=str(len(unmatched)),
                    sublabel="M-Pesa / bank slips to reconcile",
                    to="/finance",
                    attention=len(unmatched) > 0,
                ),
            ],
            primary_list_title="Unmatched payments to reconcile",
            primary_list_to="/finance",
            primary_list=[
                RoleHomeRow(
                    title=f"{p.receipt_number} · KES {float(p.amount):,.0f}",
                    subtitle=(
                        f"{p.payer_name or 'Unknown payer'} · Ref {p.account_reference or '—'}"
                    ),
                    meta=p.channel.replace("_", " "),
                    to="/finance",
                )
                for p in unmatched
            ],
            secondary_list_title="Food budgets",
            secondary_list_to="/catering",
            secondary_list=[
                RoleHomeRow(
                    title=b.title,
                    subtitle=(
                        f"Spent KES {float(b.spent_amount):,.0f} of "
                        f"KES {float(b.allocated_amount):,.0f}"
                    ),
                    meta=f"Rem KES {float(b.allocated_amount - b.spent_amount):,.0f}",
                    to="/catering",
                )
                for b in budgets
            ],
        )

    # 3. Non-Teaching Department-Scoped Home Screens
    if role == SchoolRole.NON_TEACHING_STAFF and not ctx.is_platform_override:
        # 3a. Secretary / Admissions Clerk
        if dept == StaffDepartment.ADMINISTRATION.value:
            inquiries = list(
                (
                    await db.execute(
                        select(AdmissionsInquiry)
                        .where(
                            AdmissionsInquiry.school_id == sid,
                            AdmissionsInquiry.status == InquiryStatus.NEW.value,
                        )
                        .order_by(AdmissionsInquiry.created_at.desc())
                        .limit(8)
                    )
                ).scalars()
            )
            transfers = list(
                (
                    await db.execute(
                        select(StudentLifecycleEvent, Student.first_name, Student.last_name)
                        .join(Student, Student.id == StudentLifecycleEvent.student_id)
                        .where(StudentLifecycleEvent.school_id == sid)
                        .order_by(StudentLifecycleEvent.created_at.desc())
                        .limit(6)
                    )
                ).all()
            )
            active_learners = (
                await db.execute(
                    select(func.count(Student.id)).where(
                        Student.school_id == sid, Student.status == StudentStatus.ACTIVE.value
                    )
                )
            ).scalar_one()
            return RoleHomeOut(
                profile_key="secretary",
                profile_label="Secretary / Admissions Clerk",
                calendar_status_label=cal.status_label,
                is_school_day=cal.is_school_day,
                priorities=[
                    RoleHomeItem(
                        label="New admissions inquiries",
                        value=str(len(inquiries)),
                        sublabel="Prospective parents waiting follow-up",
                        to="/students",
                        attention=len(inquiries) > 0,
                    ),
                    RoleHomeItem(
                        label="Recent transfers & lifecycle",
                        value=str(len(transfers)),
                        sublabel="Latest learner status records",
                        to="/students",
                    ),
                    RoleHomeItem(
                        label="Active learners",
                        value=str(active_learners),
                        sublabel="Class lists & guardian contacts",
                        to="/students",
                    ),
                ],
                primary_list_title="New admissions inquiries",
                primary_list_to="/students",
                primary_list=[
                    RoleHomeRow(
                        title=f"{iq.learner_name} ({iq.target_grade or 'Grade TBD'})",
                        subtitle=f"{iq.parent_name} · {iq.parent_phone}",
                        meta=iq.boarding_preference,
                        to="/students",
                    )
                    for iq in inquiries
                ],
                secondary_list_title="Recent transfers & status changes",
                secondary_list_to="/students",
                secondary_list=[
                    RoleHomeRow(
                        title=f"{fn} {ln}",
                        subtitle=ev.event_type.replace("_", " "),
                        meta=ev.event_date.isoformat(),
                        to=f"/students/{ev.student_id}",
                    )
                    for ev, fn, ln in transfers
                ],
            )

        # 3b. Matron / Boarding Master
        if dept == StaffDepartment.BOARDING.value:
            boarders_count = (
                await db.execute(
                    select(func.count(Student.id)).where(
                        Student.school_id == sid,
                        Student.status == StudentStatus.ACTIVE.value,
                        Student.boarding_status == BoardingStatus.BOARDING.value,
                    )
                )
            ).scalar_one()
            houses_count = (
                await db.execute(
                    select(func.count(BoardingHouse.id)).where(BoardingHouse.school_id == sid)
                )
            ).scalar_one()
            active_exeats = (
                await db.execute(
                    select(BoardingExeat, Student.first_name, Student.last_name)
                    .join(Student, Student.id == BoardingExeat.student_id)
                    .where(
                        BoardingExeat.school_id == sid,
                        BoardingExeat.status.in_(
                            [
                                ExeatStatus.APPROVED.value,
                                ExeatStatus.CHECKED_OUT.value,
                                ExeatStatus.OVERDUE.value,
                            ]
                        ),
                    )
                    .order_by(BoardingExeat.expected_return_at.asc())
                    .limit(8)
                )
            ).all()
            med_alerts = (
                await db.execute(
                    select(StudentMedicalProfile, Student.first_name, Student.last_name)
                    .join(Student, Student.id == StudentMedicalProfile.student_id)
                    .where(
                        StudentMedicalProfile.school_id == sid,
                        Student.boarding_status == BoardingStatus.BOARDING.value,
                    )
                    .limit(6)
                )
            ).all()
            med_filtered = [
                (m, fn, ln) for m, fn, ln in med_alerts if (m.allergies or m.chronic_conditions)
            ]
            return RoleHomeOut(
                profile_key="matron",
                profile_label="Matron / Boarding Master",
                calendar_status_label=cal.status_label,
                is_school_day=cal.is_school_day,
                priorities=[
                    RoleHomeItem(
                        label="Boarders in residence",
                        value=str(boarders_count),
                        sublabel=f"Across {houses_count} dormitory/house(s)",
                        to="/students",
                    ),
                    RoleHomeItem(
                        label="Active leave-outs (exeats)",
                        value=str(len(active_exeats)),
                        sublabel="Approved, checked out, or overdue",
                        to="/students",
                        attention=any(
                            ex.status == ExeatStatus.OVERDUE.value for ex, _, _ in active_exeats
                        ),
                    ),
                    RoleHomeItem(
                        label="Boarder medical alerts",
                        value=str(len(med_filtered)),
                        sublabel="Allergies & chronic conditions",
                        to="/students",
                        attention=len(med_filtered) > 0,
                    ),
                ],
                primary_list_title="Active boarder leave-outs (exeats)",
                primary_list_to="/students",
                primary_list=[
                    RoleHomeRow(
                        title=f"{fn} {ln}",
                        subtitle=(
                            f"{ex.reason} · Return {ex.expected_return_at.strftime('%d %b %H:%M')}"
                        ),
                        meta=ex.status.replace("_", " "),
                        to=f"/students/{ex.student_id}",
                    )
                    for ex, fn, ln in active_exeats
                ],
                secondary_list_title="Emergency medical alerts (boarders)",
                secondary_list_to="/students",
                secondary_list=[
                    RoleHomeRow(
                        title=f"{fn} {ln}",
                        subtitle=m.allergies or m.chronic_conditions or "",
                        meta=m.emergency_contact_phone or "",
                        to=f"/students/{m.student_id}",
                    )
                    for m, fn, ln in med_filtered
                ],
            )

        # 3c. School Nurse (Clinic)
        if dept == StaffDepartment.CLINIC.value:
            visits = (
                await db.execute(
                    select(StudentClinicVisit, Student.first_name, Student.last_name)
                    .join(Student, Student.id == StudentClinicVisit.student_id)
                    .where(StudentClinicVisit.school_id == sid)
                    .order_by(
                        StudentClinicVisit.visit_date.desc(),
                        StudentClinicVisit.created_at.desc(),
                    )
                    .limit(6)
                )
            ).all()
            soon = today + timedelta(days=30)
            due_imms = (
                await db.execute(
                    select(StudentImmunization, Student.first_name, Student.last_name)
                    .join(Student, Student.id == StudentImmunization.student_id)
                    .where(
                        StudentImmunization.school_id == sid,
                        StudentImmunization.next_due_date.is_not(None),
                        StudentImmunization.next_due_date <= soon,
                    )
                    .order_by(StudentImmunization.next_due_date.asc())
                    .limit(6)
                )
            ).all()
            return RoleHomeOut(
                profile_key="nurse",
                profile_label="School Nurse",
                calendar_status_label=cal.status_label,
                is_school_day=cal.is_school_day,
                priorities=[
                    RoleHomeItem(
                        label="Recent clinic visits",
                        value=str(len(visits)),
                        sublabel="Sickbay queue & follow-ups",
                        to="/students",
                    ),
                    RoleHomeItem(
                        label="Immunisations due (30 days)",
                        value=str(len(due_imms)),
                        sublabel="Upcoming vaccine boosters",
                        to="/students",
                        attention=len(due_imms) > 0,
                    ),
                ],
                primary_list_title="Clinic queue & recent visits",
                primary_list_to="/students",
                primary_list=[
                    RoleHomeRow(
                        title=f"{fn} {ln}",
                        subtitle=v.symptoms,
                        meta=v.visit_date.strftime("%d %b"),
                        to=f"/students/{v.student_id}",
                    )
                    for v, fn, ln in visits
                ],
                secondary_list_title="Due immunisations",
                secondary_list_to="/students",
                secondary_list=[
                    RoleHomeRow(
                        title=f"{fn} {ln} · {im.vaccine_name}",
                        subtitle=im.dose_label or "Booster",
                        meta=im.next_due_date.isoformat() if im.next_due_date else "",
                        to=f"/students/{im.student_id}",
                    )
                    for im, fn, ln in due_imms
                ],
            )

        # 3d. Cateress
        if dept == StaffDepartment.CATERING.value:
            meals_today = list(
                (
                    await db.execute(
                        select(MealTimetableEntry)
                        .where(
                            MealTimetableEntry.school_id == sid,
                            MealTimetableEntry.day_of_week == weekday,
                        )
                        .order_by(MealTimetableEntry.meal_slot.asc())
                    )
                ).scalars()
            )
            inv_items = list(
                (
                    await db.execute(
                        select(FoodInventoryItem).where(FoodInventoryItem.school_id == sid)
                    )
                ).scalars()
            )
            low_stock = [it for it in inv_items if it.current_stock <= it.reorder_level]
            pending_reqs = (
                await db.execute(
                    select(func.count(FoodStockRequest.id)).where(
                        FoodStockRequest.school_id == sid,
                        FoodStockRequest.status == FoodStockRequestStatus.PENDING.value,
                    )
                )
            ).scalar_one()
            return RoleHomeOut(
                profile_key="cateress",
                profile_label="Cateress",
                calendar_status_label=cal.status_label,
                is_school_day=cal.is_school_day,
                priorities=[
                    RoleHomeItem(
                        label="Today's meals planned",
                        value=str(len(meals_today)),
                        sublabel="Meal timetable slots for today",
                        to="/catering",
                    ),
                    RoleHomeItem(
                        label="Low-stock ingredients",
                        value=str(len(low_stock)),
                        sublabel="At or below reorder level",
                        to="/catering",
                        attention=len(low_stock) > 0,
                    ),
                    RoleHomeItem(
                        label="Pending stock requests",
                        value=str(pending_reqs),
                        sublabel="Waiting for Storekeeper issue",
                        to="/catering",
                    ),
                ],
                primary_list_title="Today's menu",
                primary_list_to="/catering",
                primary_list=[
                    RoleHomeRow(
                        title=m.meal_slot.replace("_", " ").title(),
                        subtitle=m.menu_description,
                        meta=m.serving_time or m.audience,
                        to="/catering",
                    )
                    for m in meals_today
                ],
                secondary_list_title="Low stock alerts",
                secondary_list_to="/catering",
                secondary_list=[
                    RoleHomeRow(
                        title=it.name,
                        subtitle=f"Reorder at {float(it.reorder_level)} {it.unit}",
                        meta=f"{float(it.current_stock)} {it.unit} left",
                        to="/catering",
                    )
                    for it in low_stock[:6]
                ],
            )

        # 3e. Storekeeper (Inventory)
        if dept == StaffDepartment.INVENTORY.value:
            pending_reqs = (
                await db.execute(
                    select(FoodStockRequest, FoodInventoryItem.name, FoodInventoryItem.unit)
                    .join(FoodInventoryItem, FoodInventoryItem.id == FoodStockRequest.item_id)
                    .where(
                        FoodStockRequest.school_id == sid,
                        FoodStockRequest.status == FoodStockRequestStatus.PENDING.value,
                    )
                    .order_by(FoodStockRequest.created_at.desc())
                    .limit(8)
                )
            ).all()
            inv_items = list(
                (
                    await db.execute(
                        select(FoodInventoryItem).where(FoodInventoryItem.school_id == sid)
                    )
                ).scalars()
            )
            low_stock = [it for it in inv_items if it.current_stock <= it.reorder_level]
            open_kits = (
                await db.execute(
                    select(func.count(SportsKitIssue.id)).where(
                        SportsKitIssue.school_id == sid,
                        SportsKitIssue.status == KitIssueStatus.ISSUED.value,
                    )
                )
            ).scalar_one()
            return RoleHomeOut(
                profile_key="storekeeper",
                profile_label="Storekeeper",
                calendar_status_label=cal.status_label,
                is_school_day=cal.is_school_day,
                priorities=[
                    RoleHomeItem(
                        label="Pending kitchen requests",
                        value=str(len(pending_reqs)),
                        sublabel="Ingredients awaiting store issue",
                        to="/catering",
                        attention=len(pending_reqs) > 0,
                    ),
                    RoleHomeItem(
                        label="Low-stock items",
                        value=str(len(low_stock)),
                        sublabel="Needs restock delivery",
                        to="/catering",
                        attention=len(low_stock) > 0,
                    ),
                    RoleHomeItem(
                        label="Sports kits checked out",
                        value=str(open_kits),
                        sublabel="Awaiting post-event return",
                        to="/cocurricular",
                    ),
                ],
                primary_list_title="Pending stock requests to issue",
                primary_list_to="/catering",
                primary_list=[
                    RoleHomeRow(
                        title=f"{iname} ({float(req.quantity_requested)} {iunit})",
                        subtitle=req.purpose,
                        meta=req.needed_date.isoformat(),
                        to="/catering",
                    )
                    for req, iname, iunit in pending_reqs
                ],
            )

        # 3f. Transport Coordinator
        if dept == StaffDepartment.TRANSPORT.value:
            routes = list(
                (
                    await db.execute(
                        select(TransportRoute).where(
                            TransportRoute.school_id == sid, TransportRoute.is_active.is_(True)
                        )
                    )
                ).scalars()
            )
            riders_count = (
                await db.execute(
                    select(func.count(StudentTransportAssignment.id)).where(
                        StudentTransportAssignment.school_id == sid,
                        StudentTransportAssignment.is_active.is_(True),
                    )
                )
            ).scalar_one()
            return RoleHomeOut(
                profile_key="transport",
                profile_label="Transport Coordinator",
                calendar_status_label=cal.status_label,
                is_school_day=cal.is_school_day,
                priorities=[
                    RoleHomeItem(
                        label="Active bus routes",
                        value=str(len(routes)),
                        sublabel="Drop-off maps & stops",
                        to="/transport",
                    ),
                    RoleHomeItem(
                        label="Assigned bus riders",
                        value=str(riders_count),
                        sublabel="Active learner manifests",
                        to="/transport",
                    ),
                ],
                primary_list_title="Active routes & manifests",
                primary_list_to="/transport",
                primary_list=[
                    RoleHomeRow(
                        title=f"{r.code} · {r.name}",
                        subtitle=f"{r.vehicle_reg or 'Bus TBD'} · {r.driver_name or 'Driver TBD'}",
                        meta=f"KES {float(r.termly_fee_two_way):,.0f}/term",
                        to="/transport",
                    )
                    for r in routes[:8]
                ],
            )

        # 3g. General Support Staff
        my_rotas = list(
            (
                await db.execute(
                    select(DutyRota)
                    .where(
                        DutyRota.school_id == sid,
                        DutyRota.membership_id == (ctx.membership.id if ctx.membership else None),
                    )
                    .order_by(DutyRota.week_start_date.desc())
                    .limit(5)
                )
            ).scalars()
        )
        my_tickets = (
            await db.execute(
                select(func.count(SupportTicket.id)).where(
                    SupportTicket.school_id == sid,
                    SupportTicket.submitted_by_user_id == ctx.user.id,
                    SupportTicket.status.in_(
                        [SupportStatus.OPEN.value, SupportStatus.IN_PROGRESS.value]
                    ),
                )
            )
        ).scalar_one()
        return RoleHomeOut(
            profile_key="general_staff",
            profile_label="Support Staff",
            calendar_status_label=cal.status_label,
            is_school_day=cal.is_school_day,
            priorities=[
                RoleHomeItem(
                    label="Assigned duty rotas",
                    value=str(len(my_rotas)),
                    sublabel="Upcoming shift schedule",
                    to="/staff",
                ),
                RoleHomeItem(
                    label="Open support tickets",
                    value=str(my_tickets),
                    sublabel="Own requests & notices",
                    to="/communications",
                ),
            ],
            primary_list_title="My duty rotas",
            primary_list_to="/staff",
            primary_list=[
                RoleHomeRow(
                    title=r.shift_label,
                    subtitle=f"{r.week_start_date.isoformat()} → {r.week_end_date.isoformat()}",
                    meta=r.rota_type.replace("_", " "),
                    to="/staff",
                )
                for r in my_rotas
            ],
        )

    # 4. Teacher (My lessons today, roll call, allergy alerts)
    if role == SchoolRole.TEACHER and not ctx.is_platform_override:
        my_lessons: list[RoleHomeRow] = []
        if cal.is_school_day and cal.in_term is not None and ctx.membership is not None:
            rows = (
                await db.execute(
                    select(TimetableSlot, StreamSubject, Stream, GradeLevel, Subject)
                    .join(StreamSubject, TimetableSlot.stream_subject_id == StreamSubject.id)
                    .join(Stream, StreamSubject.stream_id == Stream.id)
                    .join(GradeLevel, Stream.grade_level_id == GradeLevel.id)
                    .join(Subject, StreamSubject.subject_id == Subject.id)
                    .where(
                        TimetableSlot.school_id == sid,
                        TimetableSlot.term_id == cal.in_term.id,
                        TimetableSlot.day_of_week == weekday,
                        StreamSubject.teacher_membership_id == ctx.membership.id,
                    )
                    .order_by(TimetableSlot.start_time.asc())
                )
            ).all()
            my_lessons = [
                RoleHomeRow(
                    title=f"{subj.name} ({grade.name} {stream.name})",
                    subtitle=slot.room or "Classroom",
                    meta=f"{slot.start_time.strftime('%H:%M')}–{slot.end_time.strftime('%H:%M')}",
                    to="/timetables",
                )
                for slot, _ss, stream, grade, subj in rows
            ]
        allergy_rows = (
            await db.execute(
                select(StudentMedicalProfile, Student.first_name, Student.last_name)
                .join(Student, Student.id == StudentMedicalProfile.student_id)
                .where(StudentMedicalProfile.school_id == sid)
                .limit(10)
            )
        ).all()
        allergies = [
            (m, fn, ln) for m, fn, ln in allergy_rows if (m.allergies or m.chronic_conditions)
        ][:5]
        return RoleHomeOut(
            profile_key="teacher",
            profile_label="Teacher",
            calendar_status_label=cal.status_label,
            is_school_day=cal.is_school_day,
            priorities=[
                RoleHomeItem(
                    label="My lessons today",
                    value=str(len(my_lessons)) if cal.is_school_day else "—",
                    sublabel=cal.status_label,
                    to="/timetables",
                ),
                RoleHomeItem(
                    label="Learner allergy alerts",
                    value=str(len(allergies)),
                    sublabel="Medical precautions in classes",
                    to="/students",
                    attention=len(allergies) > 0,
                ),
            ],
            primary_list_title="My lessons today",
            primary_list_to="/timetables",
            primary_list=my_lessons,
            secondary_list_title="Learner allergy & medical alerts",
            secondary_list_to="/students",
            secondary_list=[
                RoleHomeRow(
                    title=f"{fn} {ln}",
                    subtitle=m.allergies or m.chronic_conditions or "",
                    meta="Medical alert",
                    to=f"/students/{m.student_id}",
                )
                for m, fn, ln in allergies
            ],
        )

    # 5. Principal / Senior Teacher / School Admin (Executive Home)
    open_absences = (
        await db.execute(
            select(func.count(AttendanceFlag.id)).where(
                AttendanceFlag.school_id == sid,
                AttendanceFlag.status == AttendanceFlagStatus.OPEN.value,
            )
        )
    ).scalar_one()
    pending_disc = (
        await db.execute(
            select(func.count(DisciplineRecord.id)).where(
                DisciplineRecord.school_id == sid,
                DisciplineRecord.approval_status == DisciplineApprovalStatus.PENDING_APPROVAL.value,
            )
        )
    ).scalar_one()
    pending_leave = (
        await db.execute(
            select(func.count(StaffLeaveRequest.id)).where(
                StaffLeaveRequest.school_id == sid,
                StaffLeaveRequest.status == LeaveStatus.PENDING.value,
            )
        )
    ).scalar_one()
    pending_fee_adj = (
        await db.execute(
            select(func.count(FeeAdjustmentRequest.id)).where(
                FeeAdjustmentRequest.school_id == sid,
                FeeAdjustmentRequest.status == FeeAdjustmentStatus.PENDING.value,
            )
        )
    ).scalar_one()

    if role == SchoolRole.PRINCIPAL and not ctx.is_platform_override:
        open_complaints = (
            await db.execute(
                select(func.count(StaffComplaint.id)).where(
                    StaffComplaint.school_id == sid,
                    StaffComplaint.recipient_role == ComplaintRecipient.PRINCIPAL.value,
                    StaffComplaint.status.in_(
                        [ComplaintStatus.SUBMITTED.value, ComplaintStatus.UNDER_REVIEW.value]
                    ),
                )
            )
        ).scalar_one()
        return RoleHomeOut(
            profile_key="principal",
            profile_label="Principal",
            calendar_status_label=cal.status_label,
            is_school_day=cal.is_school_day,
            priorities=[
                RoleHomeItem(
                    label="Approvals waiting",
                    value=str(pending_disc + pending_leave + pending_fee_adj),
                    sublabel=(
                        f"{pending_disc} discipline · {pending_leave} leave · "
                        f"{pending_fee_adj} finance"
                    ),
                    to="/finance" if pending_fee_adj > 0 else "/students",
                    attention=(pending_disc + pending_leave + pending_fee_adj) > 0,
                ),
                RoleHomeItem(
                    label="Absence escalations",
                    value=str(open_absences),
                    sublabel="Open parent follow-ups",
                    to="/students",
                    attention=open_absences > 0,
                ),
                RoleHomeItem(
                    label="Confidential complaints",
                    value=str(open_complaints),
                    sublabel="Principal inbox",
                    to="/communications",
                    attention=open_complaints > 0,
                ),
            ],
        )

    if role == SchoolRole.SENIOR_TEACHER and not ctx.is_platform_override:
        return RoleHomeOut(
            profile_key="senior_teacher",
            profile_label="Deputy / Senior Teacher",
            calendar_status_label=cal.status_label,
            is_school_day=cal.is_school_day,
            priorities=[
                RoleHomeItem(
                    label="Open absence escalations",
                    value=str(open_absences),
                    sublabel="Follow up with class teachers",
                    to="/students",
                    attention=open_absences > 0,
                ),
                RoleHomeItem(
                    label="Leave requests waiting",
                    value=str(pending_leave),
                    sublabel="Staff cover & approvals",
                    to="/staff",
                    attention=pending_leave > 0,
                ),
                RoleHomeItem(
                    label="Discipline items",
                    value=str(pending_disc),
                    sublabel="Pending review",
                    to="/students",
                    attention=pending_disc > 0,
                ),
            ],
        )

    # School Admin (Setup checklist + Admissions inquiries)
    new_inquiries = (
        await db.execute(
            select(func.count(AdmissionsInquiry.id)).where(
                AdmissionsInquiry.school_id == sid,
                AdmissionsInquiry.status == InquiryStatus.NEW.value,
            )
        )
    ).scalar_one()
    has_pay_cfg = (
        await db.execute(select(SchoolPaymentConfig.id).where(SchoolPaymentConfig.school_id == sid))
    ).first() is not None
    has_pub_site = (
        await db.execute(select(SchoolPublicSite.id).where(SchoolPublicSite.school_id == sid))
    ).first() is not None
    setup_done = sum([len(terms) > 0, has_pay_cfg, has_pub_site])
    return RoleHomeOut(
        profile_key="school_admin",
        profile_label="School Admin",
        calendar_status_label=cal.status_label,
        is_school_day=cal.is_school_day,
        priorities=[
            RoleHomeItem(
                label="Setup checklist",
                value=f"{setup_done}/3",
                sublabel="Terms, payment channels & public website",
                to="/site-settings",
            ),
            RoleHomeItem(
                label="New admissions inquiries",
                value=str(new_inquiries),
                sublabel="From school public website",
                to="/site-settings",
                attention=new_inquiries > 0,
            ),
            RoleHomeItem(
                label="Absences to follow up",
                value=str(open_absences),
                sublabel="Escalated attendance alerts",
                to="/students",
                attention=open_absences > 0,
            ),
        ],
    )
