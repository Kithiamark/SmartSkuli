from datetime import date, timedelta

from httpx import AsyncClient

from app.modules.auth.models import User
from app.modules.notifications.whatsapp import normalize_whatsapp_e164


async def _login(client: AsyncClient, identifier: str, password: str) -> str:
    resp = await client.post(
        "/api/v1/auth/login", json={"identifier": identifier, "password": password}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def test_whatsapp_e164_normalization() -> None:
    assert normalize_whatsapp_e164("0712 345 678") == "254712345678"
    assert normalize_whatsapp_e164("+254712345678") == "254712345678"
    assert normalize_whatsapp_e164("0110-987-654") == "254110987654"
    assert normalize_whatsapp_e164("722100200") == "254722100200"
    assert normalize_whatsapp_e164("") is None


async def test_phase1_granular_rbac_attendance_escalations_and_whatsapp_alerts(
    client: AsyncClient,
    platform_admin: User,
) -> None:
    super_token = await _login(client, platform_admin.email, "SuperSecret123!")
    super_h = {"Authorization": f"Bearer {super_token}"}

    # 1. Onboard School A (CBC)
    s_a = (
        await client.post(
            "/api/v1/platform/schools",
            headers=super_h,
            json={
                "name": "Nyeri CBC Academy",
                "slug": "nyeri-cbc",
                "curriculum_preset": "cbc",
                "initial_admin": {
                    "email": "admin@nyericbc.ac.ke",
                    "full_name": "Admin Nyeri",
                    "password": "Password123!",
                },
            },
        )
    ).json()["school"]["id"]

    tok_admin = await _login(client, "admin@nyericbc.ac.ke", "Password123!")
    h_admin = {"Authorization": f"Bearer {tok_admin}", "X-School-Id": s_a}

    # 2. Add Senior Teacher, Headmaster (Principal), Regular Teacher & Non-Teaching Catering Staff
    senior = (
        await client.post(
            "/api/v1/schools/members",
            headers=h_admin,
            json={
                "email": "senior@nyericbc.ac.ke",
                "phone": "+254722000011",
                "full_name": "Beatrice Senior",
                "password": "Password123!",
                "role": "senior_teacher",
            },
        )
    ).json()
    assert senior["role"] == "senior_teacher"
    assert senior["staff_number"].startswith("T-")

    catering = (
        await client.post(
            "/api/v1/schools/members",
            headers=h_admin,
            json={
                "email": "chef@nyericbc.ac.ke",
                "phone": "+254722000012",
                "full_name": "Esther Catering",
                "password": "Password123!",
                "role": "non_teaching_staff",
                "department": "catering",
            },
        )
    ).json()
    assert catering["role"] == "non_teaching_staff"
    assert catering["department"] == "catering"
    assert catering["staff_number"].startswith("NT-")

    teacher = (
        await client.post(
            "/api/v1/schools/members",
            headers=h_admin,
            json={
                "email": "t1@nyericbc.ac.ke",
                "full_name": "Peter Teacher",
                "password": "Password123!",
                "role": "teacher",
            },
        )
    ).json()
    assert teacher["staff_number"].startswith("T-")

    tok_senior = await _login(client, "senior@nyericbc.ac.ke", "Password123!")
    tok_catering = await _login(client, "chef@nyericbc.ac.ke", "Password123!")
    tok_teacher = await _login(client, "t1@nyericbc.ac.ke", "Password123!")

    h_senior = {"Authorization": f"Bearer {tok_senior}", "X-School-Id": s_a}
    h_catering = {"Authorization": f"Bearer {tok_catering}", "X-School-Id": s_a}
    h_teacher = {"Authorization": f"Bearer {tok_teacher}", "X-School-Id": s_a}

    # Verify /auth/me exposes department on memberships
    me_cat = (await client.get("/api/v1/auth/me", headers=h_catering)).json()
    assert me_cat["memberships"][0]["department"] == "catering"

    # RBAC checks:
    # - Senior Teacher CAN create a new subject / stream (academic oversight)
    new_subj = await client.post(
        "/api/v1/academics/subjects",
        headers=h_senior,
        json={"name": "French", "code": "FRN", "category": "elective"},
    )
    assert new_subj.status_code == 201, new_subj.text

    # - Non-Teaching Catering staff CANNOT create subjects or view attendance escalations (403)
    assert (
        await client.post(
            "/api/v1/academics/subjects",
            headers=h_catering,
            json={"name": "German", "code": "GER", "category": "elective"},
        )
    ).status_code == 403
    assert (
        await client.get("/api/v1/students/attendance/escalations", headers=h_catering)
    ).status_code == 403

    # 3. Admit student & link parent with Kenyan phone number
    grades = (await client.get("/api/v1/academics/grade-levels", headers=h_admin)).json()
    stream_id = grades[2]["streams"][0]["id"]
    student = (
        await client.post(
            "/api/v1/students",
            headers=h_admin,
            json={"first_name": "Aisha", "last_name": "Hassan", "stream_id": stream_id},
        )
    ).json()
    await client.post(
        f"/api/v1/students/{student['id']}/guardians",
        headers=h_admin,
        json={
            "email": "fatuma@nyericbc.ac.ke",
            "phone": "0734567890",
            "full_name": "Fatuma Hassan",
            "password": "ParentPass123!",
            "relationship_type": "mother",
            "is_primary": True,
        },
    )

    # 4. Day 1 Roll Call -> Mark ABSENT -> creates medium unexcused flag + sends WhatsApp alert!
    day1 = date.today() - timedelta(days=1)
    day2 = date.today()

    r_day1 = await client.put(
        "/api/v1/students/attendance/bulk",
        headers=h_teacher,
        json={
            "stream_id": stream_id,
            "attendance_date": day1.isoformat(),
            "records": [{"student_id": student["id"], "status": "absent"}],
        },
    )
    assert r_day1.status_code == 200, r_day1.text

    flags_d1 = (
        await client.get("/api/v1/students/attendance/escalations", headers=h_senior)
    ).json()
    assert len(flags_d1) == 1
    assert flags_d1[0]["flag_type"] == "unexcused_absence"
    assert flags_d1[0]["severity"] == "medium"
    assert flags_d1[0]["consecutive_days"] == 1
    assert flags_d1[0]["parent_notified"] is True
    assert flags_d1[0]["whatsapp_status"] == "delivered"

    # Verify WhatsApp delivery log recorded digits-only E.164 `254734567890`
    wa_logs = (await client.get("/api/v1/notifications/whatsapp-logs", headers=h_senior)).json()
    assert len(wa_logs) == 1
    assert wa_logs[0]["recipient_phone"] == "254734567890"
    assert wa_logs[0]["delivery_status"] == "delivered"

    # 5. Day 2 Roll Call -> Mark ABSENT again -> escalates to HIGH `consecutive_absence` (2 days)!
    r_day2 = await client.put(
        "/api/v1/students/attendance/bulk",
        headers=h_teacher,
        json={
            "stream_id": stream_id,
            "attendance_date": day2.isoformat(),
            "records": [{"student_id": student["id"], "status": "absent"}],
        },
    )
    assert r_day2.status_code == 200, r_day2.text

    flags_d2 = (
        await client.get("/api/v1/students/attendance/escalations", headers=h_senior)
    ).json()
    high_flag = next(f for f in flags_d2 if f["attendance_date"] == day2.isoformat())
    assert high_flag["flag_type"] == "consecutive_absence"
    assert high_flag["severity"] == "high"
    assert high_flag["consecutive_days"] == 2

    # Senior Teacher received In-App escalation notification!
    senior_notifs = (await client.get("/api/v1/notifications", headers=h_senior)).json()
    assert any("Escalation (2d Absent)" in n["title"] for n in senior_notifs["items"])

    # Overview reflects open_attendance_flags_count == 2
    ov = (await client.get("/api/v1/schools/overview", headers=h_senior)).json()
    assert ov["open_attendance_flags_count"] == 2

    # Regular teacher CANNOT resolve escalation flags (403); Senior Teacher CAN (200)
    assert (
        await client.patch(
            f"/api/v1/students/attendance/escalations/{high_flag['id']}",
            headers=h_teacher,
            json={"status": "resolved", "resolution_notes": "Attempt"},
        )
    ).status_code == 403

    resolved = await client.patch(
        f"/api/v1/students/attendance/escalations/{high_flag['id']}",
        headers=h_senior,
        json={"status": "resolved", "resolution_notes": "Called mother — child home with flu"},
    )
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["status"] == "resolved"

    # 6. Updating Day 1 roll call from absent -> excused auto-resolves Day 1's open flag!
    await client.put(
        "/api/v1/students/attendance/bulk",
        headers=h_teacher,
        json={
            "stream_id": stream_id,
            "attendance_date": day1.isoformat(),
            "records": [{"student_id": student["id"], "status": "excused"}],
        },
    )
    ov_after = (await client.get("/api/v1/schools/overview", headers=h_senior)).json()
    assert ov_after["open_attendance_flags_count"] == 0
