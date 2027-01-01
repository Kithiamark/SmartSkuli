from httpx import AsyncClient

from app.modules.auth.models import User


async def _login(client: AsyncClient, email: str, password: str) -> str:
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


async def _setup_timetable_env(client: AsyncClient, platform_admin: User) -> dict:
    super_token = await _login(client, platform_admin.email, "SuperSecret123!")
    school_resp = await client.post(
        "/api/v1/platform/schools",
        headers={"Authorization": f"Bearer {super_token}"},
        json={
            "name": "Kilimani Academy",
            "slug": "kilimani-academy",
            "curriculum_preset": "cbc",
            "timezone": "Africa/Nairobi",
            "initial_admin": {
                "email": "admin@kilimani.ac.ke",
                "full_name": "Grace Admin",
                "password": "Password123!",
            },
        },
    )
    assert school_resp.status_code == 201, school_resp.text
    school_id = school_resp.json()["school"]["id"]

    admin_token = await _login(client, "admin@kilimani.ac.ke", "Password123!")
    admin_h = {"Authorization": f"Bearer {admin_token}", "X-School-Id": school_id}

    # Add two teachers: Peter & Mary
    peter = (
        await client.post(
            "/api/v1/schools/members",
            headers=admin_h,
            json={
                "email": "peter@kilimani.ac.ke",
                "full_name": "Peter Njoroge",
                "password": "Password123!",
                "role": "teacher",
            },
        )
    ).json()
    mary = (
        await client.post(
            "/api/v1/schools/members",
            headers=admin_h,
            json={
                "email": "mary@kilimani.ac.ke",
                "full_name": "Mary Wambui",
                "password": "Password123!",
                "role": "teacher",
            },
        )
    ).json()

    peter_token = await _login(client, "peter@kilimani.ac.ke", "Password123!")
    peter_h = {"Authorization": f"Bearer {peter_token}", "X-School-Id": school_id}

    years = (await client.get("/api/v1/academics/years", headers=admin_h)).json()
    year_id = years[0]["id"]
    term_id = years[0]["terms"][0]["id"]

    grades = (await client.get("/api/v1/academics/grade-levels", headers=admin_h)).json()
    g7 = next(g for g in grades if g["code"] == "G7")
    east_id = g7["streams"][0]["id"]
    west = (
        await client.post(
            "/api/v1/academics/streams",
            headers=admin_h,
            json={"grade_level_id": g7["id"], "name": "West"},
        )
    ).json()
    west_id = west["id"]

    subjects = (await client.get("/api/v1/academics/subjects", headers=admin_h)).json()
    math_id = next(s["id"] for s in subjects if s["code"] == "MATH")
    eng_id = next(s["id"] for s in subjects if s["code"] == "ENG")

    # Stream-subject assignments
    ss_east_math = (
        await client.post(
            "/api/v1/academics/stream-subjects",
            headers=admin_h,
            json={
                "academic_year_id": year_id,
                "stream_id": east_id,
                "subject_id": math_id,
                "teacher_membership_id": peter["membership_id"],
            },
        )
    ).json()
    ss_east_eng = (
        await client.post(
            "/api/v1/academics/stream-subjects",
            headers=admin_h,
            json={
                "academic_year_id": year_id,
                "stream_id": east_id,
                "subject_id": eng_id,
                "teacher_membership_id": mary["membership_id"],
            },
        )
    ).json()
    ss_west_math = (
        await client.post(
            "/api/v1/academics/stream-subjects",
            headers=admin_h,
            json={
                "academic_year_id": year_id,
                "stream_id": west_id,
                "subject_id": math_id,
                "teacher_membership_id": peter["membership_id"],
            },
        )
    ).json()
    ss_west_eng = (
        await client.post(
            "/api/v1/academics/stream-subjects",
            headers=admin_h,
            json={
                "academic_year_id": year_id,
                "stream_id": west_id,
                "subject_id": eng_id,
                "teacher_membership_id": mary["membership_id"],
            },
        )
    ).json()

    return {
        "school_id": school_id,
        "admin_h": admin_h,
        "peter_h": peter_h,
        "peter_membership_id": peter["membership_id"],
        "mary_membership_id": mary["membership_id"],
        "term_id": term_id,
        "east_id": east_id,
        "ss_east_math": ss_east_math["id"],
        "ss_east_eng": ss_east_eng["id"],
        "ss_west_math": ss_west_math["id"],
        "ss_west_eng": ss_west_eng["id"],
    }


async def test_three_way_timetable_conflict_detection(
    client: AsyncClient,
    platform_admin: User,
) -> None:
    env = await _setup_timetable_env(client, platform_admin)
    admin_h = env["admin_h"]

    # Base slot: Monday 08:00-08:40 Grade 7 East Math (Peter) in Lab 1
    first = await client.post(
        "/api/v1/timetables/slots",
        headers=admin_h,
        json={
            "stream_subject_id": env["ss_east_math"],
            "day_of_week": 1,
            "start_time": "08:00:00",
            "end_time": "08:40:00",
            "room": "Lab 1",
        },
    )
    assert first.status_code == 201, first.text

    # 1. Stream double-booking conflict (Grade 7 East overlapping 08:20-09:00)
    stream_clash = await client.post(
        "/api/v1/timetables/slots",
        headers=admin_h,
        json={
            "stream_subject_id": env["ss_east_eng"],
            "day_of_week": 1,
            "start_time": "08:20:00",
            "end_time": "09:00:00",
            "room": "Room 2",
        },
    )
    assert stream_clash.status_code == 409
    assert "Stream conflict" in stream_clash.json()["detail"]

    # 2. Teacher double-booking conflict (Peter scheduled in Grade 7 West at 08:15-08:55)
    teacher_clash = await client.post(
        "/api/v1/timetables/slots",
        headers=admin_h,
        json={
            "stream_subject_id": env["ss_west_math"],
            "day_of_week": 1,
            "start_time": "08:15:00",
            "end_time": "08:55:00",
            "room": "Room 5",
        },
    )
    assert teacher_clash.status_code == 409
    assert "Teacher conflict" in teacher_clash.json()["detail"]
    assert "T-001" in teacher_clash.json()["detail"]

    # 3. Room double-booking conflict (Mary in Grade 7 West using 'lab 1' at 08:30-09:10)
    room_clash = await client.post(
        "/api/v1/timetables/slots",
        headers=admin_h,
        json={
            "stream_subject_id": env["ss_west_eng"],
            "day_of_week": 1,
            "start_time": "08:30:00",
            "end_time": "09:10:00",
            "room": "lab 1",
        },
    )
    assert room_clash.status_code == 409
    assert "Room conflict" in room_clash.json()["detail"]

    # 4. Back-to-back non-overlapping slot (08:40-09:20) in Lab 1 with Peter succeeds cleanly!
    back_to_back = await client.post(
        "/api/v1/timetables/slots",
        headers=admin_h,
        json={
            "stream_subject_id": env["ss_west_math"],
            "day_of_week": 1,
            "start_time": "08:40:00",
            "end_time": "09:20:00",
            "room": "Lab 1",
        },
    )
    assert back_to_back.status_code == 201


async def test_lesson_reminders_dedup_and_teacher_attendance_checkins(
    client: AsyncClient,
    platform_admin: User,
) -> None:
    env = await _setup_timetable_env(client, platform_admin)
    admin_h = env["admin_h"]
    peter_h = env["peter_h"]

    # Enroll a student in Grade 7 East (students never log in; teacher receives reminder)
    stu_resp = await client.post(
        "/api/v1/students",
        headers=admin_h,
        json={
            "first_name": "Linet",
            "last_name": "Chebet",
            "stream_id": env["east_id"],
        },
    )
    assert stu_resp.status_code == 201

    # Schedule Monday 08:00-08:40 (Peter, G7 East Math) and 09:00-09:40 (Mary, G7 East Eng)
    slot_peter = (
        await client.post(
            "/api/v1/timetables/slots",
            headers=admin_h,
            json={
                "stream_subject_id": env["ss_east_math"],
                "day_of_week": 1,
                "start_time": "08:00:00",
                "end_time": "08:40:00",
                "room": "Room 4",
            },
        )
    ).json()
    slot_mary = (
        await client.post(
            "/api/v1/timetables/slots",
            headers=admin_h,
            json={
                "stream_subject_id": env["ss_east_eng"],
                "day_of_week": 1,
                "start_time": "09:00:00",
                "end_time": "09:40:00",
                "room": "Room 4",
            },
        )
    ).json()

    # Monday 2026-05-04 04:50 UTC = 07:50 Africa/Nairobi (10 mins before 08:00 lesson)
    run1 = await client.post(
        "/api/v1/timetables/reminders/run-now?lead_minutes=15&at_utc=2026-05-04T04:50:00Z",
        headers=admin_h,
    )
    assert run1.status_code == 200, run1.text
    summary1 = run1.json()
    assert summary1["reminders_sent"] == 1
    assert summary1["notifications_created"] == 1  # Teacher Peter

    # Peter received the In-App notification
    peter_notifs = (await client.get("/api/v1/notifications", headers=peter_h)).json()
    assert peter_notifs["unread_count"] == 1
    assert "Mathematics" in peter_notifs["items"][0]["title"]

    # Peter marks his notification read
    notif_id = peter_notifs["items"][0]["id"]
    mark_read = await client.patch(f"/api/v1/notifications/{notif_id}/read", headers=peter_h)
    assert mark_read.status_code == 200
    assert mark_read.json()["is_read"] is True

    # Running reminder check again 5 minutes later (07:55 Nairobi) MUST NOT duplicate reminders!
    run2 = await client.post(
        "/api/v1/timetables/reminders/run-now?lead_minutes=15&at_utc=2026-05-04T04:55:00Z",
        headers=admin_h,
    )
    assert run2.status_code == 200
    assert run2.json()["reminders_sent"] == 0
    assert run2.json()["notifications_created"] == 0

    # Teacher Daily Attendance: Peter self checks in, blocked from marking Mary
    self_checkin = await client.put(
        "/api/v1/timetables/teacher-attendance/daily",
        headers=peter_h,
        json={
            "attendance_date": "2026-05-04",
            "status": "present",
            "check_in_time": "07:42:00",
        },
    )
    assert self_checkin.status_code == 200
    assert self_checkin.json()["teacher_name"] == "Peter Njoroge"

    forbidden_other = await client.put(
        "/api/v1/timetables/teacher-attendance/daily",
        headers=peter_h,
        json={
            "teacher_membership_id": env["mary_membership_id"],
            "attendance_date": "2026-05-04",
            "status": "absent",
        },
    )
    assert forbidden_other.status_code == 403

    # Per-Lesson Check-ins: Peter marks his own lesson taught; Admin marks Mary's missed
    peter_lesson = await client.put(
        "/api/v1/timetables/lesson-checkins",
        headers=peter_h,
        json={
            "timetable_slot_id": slot_peter["id"],
            "lesson_date": "2026-05-04",
            "status": "taught",
        },
    )
    assert peter_lesson.status_code == 200
    assert peter_lesson.json()["checkin_status"] == "taught"

    peter_on_mary = await client.put(
        "/api/v1/timetables/lesson-checkins",
        headers=peter_h,
        json={
            "timetable_slot_id": slot_mary["id"],
            "lesson_date": "2026-05-04",
            "status": "missed",
        },
    )
    assert peter_on_mary.status_code == 403

    admin_marks_missed = await client.put(
        "/api/v1/timetables/lesson-checkins",
        headers=admin_h,
        json={
            "timetable_slot_id": slot_mary["id"],
            "lesson_date": "2026-05-04",
            "status": "missed",
            "notes": "Teacher called in sick",
        },
    )
    assert admin_marks_missed.status_code == 200

    monitor = (
        await client.get(
            "/api/v1/timetables/lesson-checkins?lesson_date=2026-05-04",
            headers=admin_h,
        )
    ).json()
    statuses = {row["subject_code"]: row["checkin_status"] for row in monitor}
    assert statuses == {"MATH": "taught", "ENG": "missed"}


async def test_random_timetable_generator_preferences_never_repeats_and_teacher_edits(
    client: AsyncClient,
    platform_admin: User,
) -> None:
    env = await _setup_timetable_env(client, platform_admin)
    admin_h = env["admin_h"]
    peter_h = env["peter_h"]

    # Verify teachers received unique Teacher Numbers (T-001, T-002)
    teachers = (await client.get("/api/v1/academics/teachers", headers=admin_h)).json()
    peter_info = next(t for t in teachers if t["membership_id"] == env["peter_membership_id"])
    assert peter_info["staff_number"] == "T-001"

    # Teacher Peter generates a randomized timetable with preferences:
    # - Peter (T-001) unavailable on Friday (day 5)
    # - 4 periods/day, 3 lessons per subject/week across both East & West streams
    gen_payload = {
        "include_saturday": False,
        "include_assembly": True,
        "day_start": "08:20:00",
        "lesson_duration_minutes": 40,
        "periods_per_day": 6,
        "short_break_after_period": 2,
        "short_break_minutes": 10,
        "second_break_after_period": 4,
        "second_break_minutes": 30,
        "lunch_after_period": 6,
        "lunch_minutes": 60,
        "default_lessons_per_subject": 3,
        "max_lessons_per_subject_per_day": 1,
        "avoid_back_to_back_same_subject": True,
        "avoid_similar_subjects_adjacent": True,
        "avoid_repetitive_days": True,
        "max_teacher_consecutive_lessons": 3,
        "teacher_unavailable_days": {"T-001": [5]},
        "replace_existing": True,
    }
    gen1_resp = await client.post("/api/v1/timetables/generate", headers=peter_h, json=gen_payload)
    assert gen1_resp.status_code == 200, gen1_resp.text
    gen1 = gen1_resp.json()
    assert gen1["slots_created"] == 12  # 4 stream-subjects * 3 lessons/week
    assert gen1["unplaced_lessons"] == 0
    assert gen1["streams_scheduled"] == 2
    assert gen1["repetitive_day_pairs"] == 0
    assert gen1["same_slot_consecutive_days"] == 0

    # 1. Verify ZERO Teacher-Number double-bookings across the entire generated timetable
    teacher_times: set[tuple[str, int, str]] = set()
    for s in gen1["slots"]:
        if s["teacher_staff_number"]:
            key = (s["teacher_staff_number"], s["day_of_week"], s["start_time"])
            assert key not in teacher_times, f"Teacher clash detected: {key}"
            teacher_times.add(key)
        # 2. Verify Peter (T-001) was NEVER scheduled on Friday (day 5)
        if s["teacher_staff_number"] == "T-001":
            assert s["day_of_week"] != 5

    sig1 = {(s["stream_subject_id"], s["day_of_week"], s["start_time"]) for s in gen1["slots"]}

    # 3. Generate again -> MUST NEVER look the same twice!
    gen2_resp = await client.post("/api/v1/timetables/generate", headers=peter_h, json=gen_payload)
    assert gen2_resp.status_code == 200, gen2_resp.text
    gen2 = gen2_resp.json()
    assert gen2["distinct_from_previous"] is True
    sig2 = {(s["stream_subject_id"], s["day_of_week"], s["start_time"]) for s in gen2["slots"]}
    assert sig2 != sig1

    # 4. Teacher edits a generated slot afterward cleanly
    slot_to_edit = gen2["slots"][0]
    edit_resp = await client.patch(
        f"/api/v1/timetables/slots/{slot_to_edit['id']}",
        headers=peter_h,
        json={"room": "Science Lab B", "notes": "Moved for practical"},
    )
    assert edit_resp.status_code == 200, edit_resp.text
    assert edit_resp.json()["room"] == "Science Lab B"

    # 5. Per-school reminder lead-time setting persists cleanly
    set_resp = await client.patch(
        "/api/v1/schools/settings",
        headers=admin_h,
        json={"lesson_reminder_lead_minutes": 20},
    )
    assert set_resp.status_code == 200
    assert set_resp.json()["settings"]["lesson_reminder_lead_minutes"] == 20
