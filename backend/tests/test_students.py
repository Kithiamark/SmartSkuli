from datetime import date

from httpx import AsyncClient

from app.modules.auth.models import User


async def _login(client: AsyncClient, identifier: str, password: str) -> str:
    resp = await client.post(
        "/api/v1/auth/login", json={"identifier": identifier, "password": password}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


async def _setup_school_with_staff(client: AsyncClient, platform_admin: User) -> dict:
    super_token = await _login(client, platform_admin.email, "SuperSecret123!")
    school_resp = await client.post(
        "/api/v1/platform/schools",
        headers={"Authorization": f"Bearer {super_token}"},
        json={
            "name": "Greenhills Academy",
            "slug": "greenhills-academy",
            "curriculum_preset": "cbc",
            "initial_admin": {
                "email": "admin@greenhills.ac.ke",
                "full_name": "Amina Ochieng",
                "password": "Password123!",
            },
        },
    )
    assert school_resp.status_code == 201, school_resp.text
    school_id = school_resp.json()["school"]["id"]

    admin_token = await _login(client, "admin@greenhills.ac.ke", "Password123!")
    admin_headers = {"Authorization": f"Bearer {admin_token}", "X-School-Id": school_id}

    # Add a teacher
    t_resp = await client.post(
        "/api/v1/schools/members",
        headers=admin_headers,
        json={
            "email": "teacher@greenhills.ac.ke",
            "full_name": "Peter Njoroge",
            "password": "Password123!",
            "role": "teacher",
        },
    )
    assert t_resp.status_code == 201
    teacher_token = await _login(client, "teacher@greenhills.ac.ke", "Password123!")
    teacher_headers = {"Authorization": f"Bearer {teacher_token}", "X-School-Id": school_id}

    grades = (await client.get("/api/v1/academics/grade-levels", headers=admin_headers)).json()
    stream_id = grades[2]["streams"][0]["id"]  # Grade 1 East

    # Assign Peter as Class Teacher for Grade 1 East
    ct_resp = await client.patch(
        f"/api/v1/academics/streams/{stream_id}",
        headers=admin_headers,
        json={"class_teacher_membership_id": t_resp.json()["membership_id"]},
    )
    assert ct_resp.status_code == 200

    return {
        "school_id": school_id,
        "admin_headers": admin_headers,
        "teacher_headers": teacher_headers,
        "stream_id": stream_id,
    }


async def test_student_admission_auto_and_manual_numbers_portal_and_medical(
    client: AsyncClient,
    platform_admin: User,
) -> None:
    env = await _setup_school_with_staff(client, platform_admin)
    admin_h = env["admin_headers"]
    teacher_h = env["teacher_headers"]

    # 1. Admit student with auto-generated admission number
    s1_resp = await client.post(
        "/api/v1/students",
        headers=admin_h,
        json={
            "first_name": "Wanjiru",
            "last_name": "Kariuki",
            "gender": "female",
            "admission_date": "2026-01-12",
            "boarding_status": "day",
            "stream_id": env["stream_id"],
        },
    )
    assert s1_resp.status_code == 201, s1_resp.text
    s1 = s1_resp.json()
    assert s1["admission_number"] == "GA-2026-0001"
    assert s1["has_portal_account"] is False
    assert len(s1["enrollments"]) == 1
    assert s1["enrollments"][0]["stream_label"] == "Grade 1 East"
    assert s1["class_teacher"]["full_name"] == "Peter Njoroge"
    # Default-to-all subjects: every school subject starts with is_taking=True
    assert len(s1["subjects"]) > 0
    assert all(subj["is_taking"] is True for subj in s1["subjects"])

    # 2. Student direct login is strictly disabled at admission & later
    blocked_portal = await client.post(
        "/api/v1/students",
        headers=admin_h,
        json={
            "first_name": "Kevin",
            "last_name": "Otieno",
            "stream_id": env["stream_id"],
            "portal_account": {
                "email": "kevin.student@greenhills.ac.ke",
                "password": "StudentPass123!",
            },
        },
    )
    assert blocked_portal.status_code == 400

    blocked_later = await client.post(
        f"/api/v1/students/{s1['id']}/portal-account",
        headers=admin_h,
        json={"email": "wanjiru.student@greenhills.ac.ke", "password": "StudentPass123!"},
    )
    assert blocked_later.status_code == 403

    # 3. Admit student with manual legacy admission number
    s2_resp = await client.post(
        "/api/v1/students",
        headers=admin_h,
        json={
            "first_name": "Kevin",
            "last_name": "Otieno",
            "admission_number": "legacy-042",
            "nemis_upi": "ke-upi-9988",
            "gender": "male",
            "admission_date": "2026-01-12",
            "boarding_status": "boarding",
            "stream_id": env["stream_id"],
        },
    )
    assert s2_resp.status_code == 201, s2_resp.text
    s2 = s2_resp.json()
    assert s2["admission_number"] == "LEGACY-042"
    assert s2["nemis_upi"] == "KE-UPI-9988"

    # 4. Teacher updates passport photo & looks up student directly by admission number
    sample_photo = "data:image/jpeg;base64,/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAA=="
    photo_resp = await client.put(
        f"/api/v1/students/{s1['id']}/photo",
        headers=teacher_h,
        json={"photo_data_url": sample_photo},
    )
    assert photo_resp.status_code == 200
    assert photo_resp.json()["photo_url"] == sample_photo

    by_adm = await client.get("/api/v1/students/by-admission/ga-2026-0001", headers=teacher_h)
    assert by_adm.status_code == 200
    assert by_adm.json()["id"] == s1["id"]
    assert by_adm.json()["photo_url"] == sample_photo

    # 5. Teacher checks out a subject student is NOT doing + posts grade on another subject
    first_subj = s1["subjects"][0]
    second_subj = s1["subjects"][1]
    opt_out_resp = await client.put(
        f"/api/v1/students/{s1['id']}/subjects/{first_subj['subject_id']}",
        headers=teacher_h,
        json={"is_taking": False, "reason": "Elective not taken"},
    )
    assert opt_out_resp.status_code == 200
    toggled = next(
        item
        for item in opt_out_resp.json()["subjects"]
        if item["subject_id"] == first_subj["subject_id"]
    )
    assert toggled["is_taking"] is False

    score_resp = await client.post(
        f"/api/v1/students/{s1['id']}/scores",
        headers=teacher_h,
        json={
            "subject_id": second_subj["subject_id"],
            "assessment_name": "CAT 1",
            "score": 84,
            "max_score": 100,
            "remarks": "Great progress",
        },
    )
    assert score_resp.status_code == 201, score_resp.text
    assert score_resp.json()["grade_label"] == "EE"

    # Medical profile + clinic visit
    med_resp = await client.put(
        f"/api/v1/students/{s1['id']}/medical",
        headers=teacher_h,
        json={
            "blood_group": "O+",
            "allergies": "Peanuts",
            "emergency_contact_name": "Jane Kariuki",
            "emergency_contact_phone": "+254712345678",
        },
    )
    assert med_resp.status_code == 200
    assert med_resp.json()["blood_group"] == "O+"

    visit_resp = await client.post(
        f"/api/v1/students/{s1['id']}/clinic-visits",
        headers=teacher_h,
        json={
            "visit_date": "2026-02-10",
            "symptoms": "Mild headache",
            "action_taken": "Rested in sickbay for 45 mins, hydrated",
            "parent_notified": True,
        },
    )
    assert visit_resp.status_code == 201

    dossier = (await client.get(f"/api/v1/students/{s1['id']}", headers=admin_h)).json()
    assert dossier["medical_profile"]["allergies"] == "Peanuts"
    assert len(dossier["clinic_visits"]) == 1
    assert dossier["clinic_visits"][0]["recorded_by_name"] == "Peter Njoroge"
    assert len(dossier["scores"]) == 1
    assert any(item["kind"] == "grade" for item in dossier["activity_feed"])


async def test_discipline_approval_workflow_guardian_isolation_and_bulk_attendance(
    client: AsyncClient,
    platform_admin: User,
) -> None:
    env = await _setup_school_with_staff(client, platform_admin)
    admin_h = env["admin_headers"]
    teacher_h = env["teacher_headers"]

    s1 = (
        await client.post(
            "/api/v1/students",
            headers=admin_h,
            json={
                "first_name": "Faith",
                "last_name": "Mutua",
                "stream_id": env["stream_id"],
            },
        )
    ).json()
    s2 = (
        await client.post(
            "/api/v1/students",
            headers=admin_h,
            json={
                "first_name": "Samuel",
                "last_name": "Kiprop",
                "stream_id": env["stream_id"],
            },
        )
    ).json()

    # Link Guardian 1 to Faith ONLY
    g1_resp = await client.post(
        f"/api/v1/students/{s1['id']}/guardians",
        headers=admin_h,
        json={
            "email": "parent.faith@example.com",
            "full_name": "Mary Mutua",
            "phone": "+254700111222",
            "password": "ParentPass123!",
            "relationship_type": "mother",
            "is_primary": True,
        },
    )
    assert g1_resp.status_code == 201

    # Teacher logs a MINOR incident (auto-approved, visible to guardian)
    minor_resp = await client.post(
        f"/api/v1/students/{s1['id']}/discipline",
        headers=teacher_h,
        json={
            "category": "minor",
            "severity": "low",
            "title": "Late to morning assembly",
            "description": "Arrived 15 minutes after assembly started.",
            "action_taken": "Verbal counseling",
            "visible_to_guardian": True,
        },
    )
    assert minor_resp.status_code == 201
    assert minor_resp.json()["approval_status"] == "approved"
    assert minor_resp.json()["visible_to_guardian"] is True

    # Teacher logs a SUSPENSION (major -> waits for Principal/Admin approval, hidden from parent!)
    major_resp = await client.post(
        f"/api/v1/students/{s1['id']}/discipline",
        headers=teacher_h,
        json={
            "category": "suspension",
            "severity": "high",
            "title": "Damaged lab equipment",
            "description": "Recommended 3-day suspension after incident in science lab.",
            "visible_to_guardian": True,
        },
    )
    assert major_resp.status_code == 201
    major_record = major_resp.json()
    assert major_record["approval_status"] == "pending_approval"
    assert major_record["visible_to_guardian"] is False

    # Teacher CANNOT approve their own major record (403)
    teacher_approve = await client.patch(
        f"/api/v1/students/discipline/{major_record['id']}/review",
        headers=teacher_h,
        json={"decision": "approved"},
    )
    assert teacher_approve.status_code == 403

    # Guardian logs in using KENYAN PHONE NUMBER (0700111222 -> matches +254700111222)!
    parent_token = await _login(client, "0700111222", "ParentPass123!")
    parent_h = {"Authorization": f"Bearer {parent_token}", "X-School-Id": env["school_id"]}

    parent_students = (await client.get("/api/v1/students", headers=parent_h)).json()
    assert [row["id"] for row in parent_students] == [s1["id"]]

    blocked = await client.get(f"/api/v1/students/{s2['id']}", headers=parent_h)
    assert blocked.status_code == 403

    faith_before = (await client.get(f"/api/v1/students/{s1['id']}", headers=parent_h)).json()
    assert [d["title"] for d in faith_before["discipline_records"]] == ["Late to morning assembly"]

    # Parent contacts Class Teacher right from student profile -> notifies Peter Njoroge
    msg_resp = await client.post(
        f"/api/v1/students/{s1['id']}/messages",
        headers=parent_h,
        json={"subject": "Homework query", "body": "How is Faith doing in Math this week?"},
    )
    assert msg_resp.status_code == 201
    assert msg_resp.json()["recipient_name"] == "Peter Njoroge"

    teacher_notifs = (await client.get("/api/v1/notifications", headers=teacher_h)).json()
    assert teacher_notifs["unread_count"] == 1
    assert teacher_notifs["items"][0]["category"] == "parent_message"

    # School Admin sees pending suspension in approval queue and approves it
    pending = (await client.get("/api/v1/students/discipline/pending", headers=admin_h)).json()
    assert len(pending) == 1
    assert pending[0]["id"] == major_record["id"]

    approve_resp = await client.patch(
        f"/api/v1/students/discipline/{major_record['id']}/review",
        headers=admin_h,
        json={
            "decision": "approved",
            "review_notes": "Reviewed with science teacher; approved 2-day suspension.",
            "visible_to_guardian": True,
        },
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["approval_status"] == "approved"
    assert approve_resp.json()["approved_by_name"] == "Amina Ochieng"

    # Guardian now sees BOTH approved records AND received automated In-App Notifications!
    faith_after = (await client.get(f"/api/v1/students/{s1['id']}", headers=parent_h)).json()
    assert len(faith_after["discipline_records"]) == 2
    assert all(r["parent_notified"] is True for r in faith_after["discipline_records"])

    parent_notifs = (await client.get("/api/v1/notifications", headers=parent_h)).json()
    assert parent_notifs["unread_count"] == 2
    assert all(item["category"] == "discipline" for item in parent_notifs["items"])

    # Admin marks the suspension resolved with follow-up notes
    resolve_resp = await client.patch(
        f"/api/v1/students/discipline/{major_record['id']}/resolve",
        headers=admin_h,
        json={
            "resolution_status": "resolved",
            "resolution_notes": "Parent meeting held; student returned to class.",
        },
    )
    assert resolve_resp.status_code == 200
    assert resolve_resp.json()["resolution_status"] == "resolved"

    # Unlink guardian cleanly
    unlink_resp = await client.delete(
        f"/api/v1/students/{s1['id']}/guardians/{g1_resp.json()['id']}",
        headers=admin_h,
    )
    assert unlink_resp.status_code == 204

    # Bulk Stream Promotion (2026 Grade 1 East -> 2027 Grade 2 East)
    years = (await client.get("/api/v1/academics/years", headers=admin_h)).json()
    y2026_id = years[0]["id"]
    y2027 = (
        await client.post(
            "/api/v1/academics/years",
            headers=admin_h,
            json={"name": "2027", "start_date": "2027-01-04", "end_date": "2027-11-19"},
        )
    ).json()
    grades = (await client.get("/api/v1/academics/grade-levels", headers=admin_h)).json()
    g2_stream_id = next(g for g in grades if g["code"] == "G2")["streams"][0]["id"]

    promo_resp = await client.post(
        "/api/v1/students/promote-stream",
        headers=admin_h,
        json={
            "from_academic_year_id": y2026_id,
            "from_stream_id": env["stream_id"],
            "to_academic_year_id": y2027["id"],
            "to_stream_id": g2_stream_id,
        },
    )
    assert promo_resp.status_code == 200, promo_resp.text
    assert promo_resp.json()["promoted_count"] == 2
    assert promo_resp.json()["skipped_count"] == 0

    faith_promoted = (await client.get(f"/api/v1/students/{s1['id']}", headers=admin_h)).json()
    assert len(faith_promoted["enrollments"]) == 2
    assert faith_promoted["enrollments"][0]["stream_label"] == "Grade 2 East"
    assert faith_promoted["enrollments"][1]["status"] == "promoted"

    # Bulk Daily Attendance (create + idempotent update)
    today_iso = date(2026, 5, 4).isoformat()
    att1 = await client.put(
        "/api/v1/students/attendance/bulk",
        headers=teacher_h,
        json={
            "stream_id": env["stream_id"],
            "attendance_date": today_iso,
            "records": [
                {"student_id": s1["id"], "status": "present"},
                {"student_id": s2["id"], "status": "absent", "remarks": "Sick"},
            ],
        },
    )
    assert att1.status_code == 200
    assert len(att1.json()) == 2

    # Re-marking same date updates Samuel from absent -> late cleanly
    att2 = await client.put(
        "/api/v1/students/attendance/bulk",
        headers=teacher_h,
        json={
            "stream_id": env["stream_id"],
            "attendance_date": today_iso,
            "records": [
                {"student_id": s2["id"], "status": "late", "remarks": "Arrived 9:00 AM"},
            ],
        },
    )
    assert att2.status_code == 200
    by_student = {r["student_id"]: r["status"] for r in att2.json()}
    assert by_student == {s1["id"]: "present", s2["id"]: "late"}

    faith_dossier = (await client.get(f"/api/v1/students/{s1['id']}", headers=admin_h)).json()
    assert faith_dossier["attendance_summary"]["present"] == 1
    assert faith_dossier["attendance_summary"]["total_days"] == 1
