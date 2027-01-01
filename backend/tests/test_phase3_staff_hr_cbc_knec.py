import io

from httpx import AsyncClient
from openpyxl import load_workbook

from app.modules.auth.models import User


async def _login(client: AsyncClient, identifier: str, password: str) -> str:
    resp = await client.post(
        "/api/v1/auth/login", json={"identifier": identifier, "password": password}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


async def test_phase3_cbc_cats_knec_sba_exports_and_staff_hr_leave_rotas(
    client: AsyncClient,
    platform_admin: User,
) -> None:
    super_token = await _login(client, platform_admin.email, "SuperSecret123!")
    super_h = {"Authorization": f"Bearer {super_token}"}

    # 1. Onboard a CBC school
    s_id = (
        await client.post(
            "/api/v1/platform/schools",
            headers=super_h,
            json={
                "name": "Eldoret CBE Junior School",
                "slug": "eldoret-cbe",
                "curriculum_preset": "cbc",
                "initial_admin": {
                    "email": "admin@eldoretcbe.ac.ke",
                    "full_name": "Principal Kibet",
                    "password": "Password123!",
                },
            },
        )
    ).json()["school"]["id"]

    tok_admin = await _login(client, "admin@eldoretcbe.ac.ke", "Password123!")
    h_admin = {"Authorization": f"Bearer {tok_admin}", "X-School-Id": s_id}

    # Add Senior Teacher, Regular Teacher, and Catering Staff
    senior_member = (
        await client.post(
            "/api/v1/schools/members",
            headers=h_admin,
            json={
                "email": "senior@eldoretcbe.ac.ke",
                "full_name": "Grace Chebet",
                "password": "Password123!",
                "role": "senior_teacher",
                "department": "academics",
            },
        )
    ).json()
    teacher_member = (
        await client.post(
            "/api/v1/schools/members",
            headers=h_admin,
            json={
                "email": "teacher@eldoretcbe.ac.ke",
                "full_name": "Samuel Kiprop",
                "password": "Password123!",
                "role": "teacher",
                "department": "academics",
            },
        )
    ).json()
    chef_member = (
        await client.post(
            "/api/v1/schools/members",
            headers=h_admin,
            json={
                "email": "chef@eldoretcbe.ac.ke",
                "full_name": "Peter Ochieng",
                "password": "Password123!",
                "role": "non_teaching_staff",
                "department": "catering",
            },
        )
    ).json()

    tok_senior = await _login(client, "senior@eldoretcbe.ac.ke", "Password123!")
    tok_teacher = await _login(client, "teacher@eldoretcbe.ac.ke", "Password123!")
    tok_chef = await _login(client, "chef@eldoretcbe.ac.ke", "Password123!")
    h_senior = {"Authorization": f"Bearer {tok_senior}", "X-School-Id": s_id}
    h_teacher = {"Authorization": f"Bearer {tok_teacher}", "X-School-Id": s_id}
    h_chef = {"Authorization": f"Bearer {tok_chef}", "X-School-Id": s_id}

    # 2. CBC/CBE CAT with Difficulty Level, Covered Syllabus Topics & Bloom's Level
    subjects = (await client.get("/api/v1/academics/subjects", headers=h_admin)).json()
    grades = (await client.get("/api/v1/academics/grade-levels", headers=h_admin)).json()
    topics = (await client.get("/api/v1/academics/topics", headers=h_admin)).json()
    math_subj = subjects[0]
    grade_0 = grades[0]
    stream_id = grade_0["streams"][0]["id"]
    topic_ids = [t["id"] for t in topics[:2]]

    cat_resp = await client.post(
        "/api/v1/learning/assessments",
        headers=h_teacher,
        json={
            "subject_id": math_subj["id"],
            "grade_level_id": grade_0["id"],
            "title": "Term 1 CBE Competency CAT",
            "assessment_type": "cat",
            "difficulty_level": "hard",
            "covered_topic_ids": topic_ids,
            "covered_topics": [{"title": "Problem Solving Applications", "strand_code": "STR-9"}],
            "duration_minutes": 45,
            "questions": [
                {
                    "question_type": "mcq",
                    "prompt": "Solve 3x - 6 = 12",
                    "options": [
                        {"key": "A", "text": "4"},
                        {"key": "B", "text": "6"},
                    ],
                    "correct_option": "B",
                    "marks": 2,
                    "difficulty_level": "easy",
                    "bloom_level": "apply",
                },
                {
                    "question_type": "short_answer",
                    "prompt": "Explain how linear equations model school budget allocation.",
                    "marks": 5,
                    "difficulty_level": "hard",
                    "bloom_level": "evaluate",
                },
            ],
        },
    )
    assert cat_resp.status_code == 201, cat_resp.text
    cat = cat_resp.json()
    assert cat["difficulty_level"] == "hard"
    assert len(cat["covered_topics"]) >= 1
    assert any(t["title"] == "Problem Solving Applications" for t in cat["covered_topics"])
    assert cat["questions"][0]["difficulty_level"] == "easy"
    assert cat["questions"][0]["bloom_level"] == "apply"
    assert cat["questions"][1]["difficulty_level"] == "hard"
    assert cat["questions"][1]["bloom_level"] == "evaluate"

    # Update CAT difficulty to mixed
    upd_cat = await client.patch(
        f"/api/v1/learning/assessments/{cat['id']}",
        headers=h_teacher,
        json={"difficulty_level": "mixed"},
    )
    assert upd_cat.status_code == 200, upd_cat.text
    assert upd_cat.json()["difficulty_level"] == "mixed"

    # 3. KNEC CBA / SBA Compliance Export (CSV & Excel)
    years = (await client.get("/api/v1/academics/years", headers=h_admin)).json()
    term_id = years[0]["terms"][0]["id"]

    student = (
        await client.post(
            "/api/v1/students",
            headers=h_admin,
            json={
                "first_name": "Faith",
                "last_name": "Jepchirchir",
                "gender": "female",
                "boarding_status": "day",
                "nemis_upi": "KE-UPI-554433",
                "knec_assessment_number": "A00987654",
                "stream_id": stream_id,
            },
        )
    ).json()

    exam = (
        await client.post(
            "/api/v1/grading/exams",
            headers=h_admin,
            json={
                "term_id": term_id,
                "name": "Term 1 SBA",
                "exam_type": "endterm",
                "weight_percent": 100,
                "max_score": 100,
            },
        )
    ).json()

    save_marks = await client.put(
        "/api/v1/grading/marksheet/bulk",
        headers=h_teacher,
        json={
            "exam_cycle_id": exam["id"],
            "stream_id": stream_id,
            "subject_id": math_subj["id"],
            "entries": [
                {"student_id": student["id"], "raw_score": 92, "remarks": "Outstanding mastery"}
            ],
        },
    )
    assert save_marks.status_code == 200, save_marks.text

    # Save CBC core competencies on report card
    remark_resp = await client.put(
        f"/api/v1/grading/report-card/{student['id']}/remarks",
        headers=h_teacher,
        json={
            "term_id": term_id,
            "class_teacher_remark": "Shows strong numeracy skills",
            "competencies": {"Critical Thinking": "EE1", "Communication": "ME1"},
        },
    )
    assert remark_resp.status_code == 200, remark_resp.text

    # Regular teacher blocked from KNEC school-wide compliance export
    blocked_export = await client.get(
        f"/api/v1/grading/exports/knec-sba?term_id={term_id}&format=csv",
        headers=h_teacher,
    )
    assert blocked_export.status_code == 403

    # Senior teacher exports CSV & Excel
    csv_resp = await client.get(
        f"/api/v1/grading/exports/knec-sba?term_id={term_id}&format=csv",
        headers=h_senior,
    )
    assert csv_resp.status_code == 200, csv_resp.text
    csv_text = csv_resp.text
    assert "KNEC Assessment Number" in csv_text
    assert "A00987654" in csv_text
    assert "KE-UPI-554433" in csv_text
    assert "EE1" in csv_text
    assert "Critical Thinking: EE1" in csv_text

    xlsx_resp = await client.get(
        f"/api/v1/grading/exports/knec-sba?term_id={term_id}&format=xlsx",
        headers=h_senior,
    )
    assert xlsx_resp.status_code == 200, xlsx_resp.text
    wb = load_workbook(io.BytesIO(xlsx_resp.content))
    ws = wb["KNEC SBA Outcomes"]
    rows = list(ws.iter_rows(values_only=True))
    assert rows[1][1] == "KNEC Assessment Number"
    assert any(r[1] == "A00987654" and r[10] == "EE1" for r in rows[2:])

    # 4. Staff HR Profiles (Teaching TSC & Non-Teaching)
    t_prof_resp = await client.put(
        f"/api/v1/staff/profiles/{teacher_member['membership_id']}",
        headers=h_senior,
        json={
            "staff_category": "teaching",
            "designation": "Mathematics Teacher",
            "tsc_number": "612485",
            "tsc_employment_terms": "pnp",
            "job_group": "C3",
            "qualification": "B.Ed Science",
            "tpad_status": "Compliant Term 1",
            "insurance_provider": "Minet (TSC)",
            "insurance_policy_number": "MIN-88210",
        },
    )
    assert t_prof_resp.status_code == 200, t_prof_resp.text
    assert t_prof_resp.json()["tsc_number"] == "612485"
    assert t_prof_resp.json()["job_group"] == "C3"

    nt_prof_resp = await client.put(
        f"/api/v1/staff/profiles/{chef_member['membership_id']}",
        headers=h_senior,
        json={
            "staff_category": "non_teaching",
            "designation": "Head Chef",
            "department": "catering",
            "insurance_provider": "SHA",
            "insurance_policy_number": "SHA-44021",
            "next_of_kin_name": "Mary Ochieng",
            "next_of_kin_phone": "+254711223344",
        },
    )
    assert nt_prof_resp.status_code == 200, nt_prof_resp.text
    assert nt_prof_resp.json()["designation"] == "Head Chef"

    # Regular teacher cannot edit HR profiles
    assert (
        await client.put(
            f"/api/v1/staff/profiles/{teacher_member['membership_id']}",
            headers=h_teacher,
            json={"job_group": "D5"},
        )
    ).status_code == 403

    teaching_list = (
        await client.get("/api/v1/staff/profiles?category=teaching", headers=h_teacher)
    ).json()
    non_teaching_list = (
        await client.get("/api/v1/staff/profiles?category=non_teaching", headers=h_teacher)
    ).json()
    assert any(p["tsc_number"] == "612485" for p in teaching_list)
    assert any(p["designation"] == "Head Chef" for p in non_teaching_list)
    assert all(p["staff_category"] == "non_teaching" for p in non_teaching_list)

    # 5. Staff Leave Workflow & Privacy
    t_leave = await client.post(
        "/api/v1/staff/leave",
        headers=h_teacher,
        json={
            "leave_type": "compassionate",
            "start_date": "2026-05-10",
            "end_date": "2026-05-12",
            "reason": "Family bereavement; Mr. Kibet covering Grade 7 East.",
        },
    )
    assert t_leave.status_code == 201, t_leave.text
    assert t_leave.json()["days_requested"] == 3

    chef_leave = await client.post(
        "/api/v1/staff/leave",
        headers=h_chef,
        json={
            "leave_type": "annual",
            "start_date": "2026-06-01",
            "end_date": "2026-06-05",
            "reason": "Scheduled annual kitchen rotation leave.",
        },
    )
    assert chef_leave.status_code == 201

    # Regular teacher only sees own leave requests
    teacher_leaves = (await client.get("/api/v1/staff/leave", headers=h_teacher)).json()
    assert len(teacher_leaves) == 1
    assert teacher_leaves[0]["membership_id"] == teacher_member["membership_id"]

    # Regular teacher cannot approve leave
    assert (
        await client.patch(
            f"/api/v1/staff/leave/{t_leave.json()['id']}/review",
            headers=h_teacher,
            json={"decision": "approved"},
        )
    ).status_code == 403

    # Senior teacher sees all school leave requests and approves
    all_leaves = (await client.get("/api/v1/staff/leave", headers=h_senior)).json()
    assert len(all_leaves) == 2

    approved = await client.patch(
        f"/api/v1/staff/leave/{t_leave.json()['id']}/review",
        headers=h_senior,
        json={"decision": "approved", "review_notes": "Approved — cover confirmed."},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    assert approved.json()["reviewed_by_name"] == senior_member["full_name"]

    # 6. Weekly Duty Rotas
    tod_rota = await client.post(
        "/api/v1/staff/duty-rotas",
        headers=h_senior,
        json={
            "membership_id": teacher_member["membership_id"],
            "rota_type": "teacher_on_duty",
            "week_start_date": "2026-05-18",
            "week_end_date": "2026-05-22",
            "shift_label": "Week 3 TOD",
            "area_or_station": "Assembly & Parade Ground",
        },
    )
    assert tod_rota.status_code == 201, tod_rota.text

    chef_rota = await client.post(
        "/api/v1/staff/duty-rotas",
        headers=h_senior,
        json={
            "membership_id": chef_member["membership_id"],
            "rota_type": "non_teaching_shift",
            "week_start_date": "2026-05-18",
            "week_end_date": "2026-05-22",
            "shift_label": "Morning Breakfast Shift",
            "area_or_station": "Main Dining Kitchen",
        },
    )
    assert chef_rota.status_code == 201, chef_rota.text

    # Regular teacher cannot create or delete rotas
    assert (
        await client.post(
            "/api/v1/staff/duty-rotas",
            headers=h_teacher,
            json={
                "membership_id": teacher_member["membership_id"],
                "rota_type": "gate_duty",
                "week_start_date": "2026-05-25",
                "week_end_date": "2026-05-29",
                "shift_label": "Unauthorized",
            },
        )
    ).status_code == 403
    assert (
        await client.delete(f"/api/v1/staff/duty-rotas/{tod_rota.json()['id']}", headers=h_teacher)
    ).status_code == 403

    rotas = (
        await client.get("/api/v1/staff/duty-rotas?rota_type=teacher_on_duty", headers=h_teacher)
    ).json()
    assert len(rotas) == 1
    assert rotas[0]["shift_label"] == "Week 3 TOD"

    del_resp = await client.delete(
        f"/api/v1/staff/duty-rotas/{chef_rota.json()['id']}", headers=h_senior
    )
    assert del_resp.status_code == 204
