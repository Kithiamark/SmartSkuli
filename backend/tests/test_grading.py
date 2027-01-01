import base64

from httpx import AsyncClient

from app.modules.auth.models import User


async def _login(client: AsyncClient, identifier: str, password: str) -> str:
    resp = await client.post(
        "/api/v1/auth/login", json={"identifier": identifier, "password": password}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


async def test_grading_end_to_end_marksheet_exemptions_merit_deviation_subject_analysis_and_reports(
    client: AsyncClient,
    platform_admin: User,
) -> None:
    super_token = await _login(client, platform_admin.email, "SuperSecret123!")
    super_h = {"Authorization": f"Bearer {super_token}"}

    # 1. Onboard a CBC school and an 8-4-4 school to verify BOTH Kenyan grading presets
    cbc_school = (
        await client.post(
            "/api/v1/platform/schools",
            headers=super_h,
            json={
                "name": "Kilimani CBC Academy",
                "slug": "kilimani-cbc",
                "curriculum_preset": "cbc",
                "initial_admin": {
                    "email": "admin@kilimani.ac.ke",
                    "full_name": "Wanjiku Principal",
                    "password": "Password123!",
                },
            },
        )
    ).json()["school"]["id"]

    kcse_school = (
        await client.post(
            "/api/v1/platform/schools",
            headers=super_h,
            json={
                "name": "Rift Valley High School",
                "slug": "rift-valley-high",
                "curriculum_preset": "844",
                "initial_admin": {
                    "email": "admin@riftvalley.ac.ke",
                    "full_name": "Kiprotich Principal",
                    "password": "Password123!",
                },
            },
        )
    ).json()["school"]["id"]

    tok_cbc = await _login(client, "admin@kilimani.ac.ke", "Password123!")
    tok_kcse = await _login(client, "admin@riftvalley.ac.ke", "Password123!")
    h_cbc = {"Authorization": f"Bearer {tok_cbc}", "X-School-Id": cbc_school}
    h_kcse = {"Authorization": f"Bearer {tok_kcse}", "X-School-Id": kcse_school}

    # Verify auto-bootstrapped grading schemes
    cbc_schemes = (await client.get("/api/v1/grading/schemes", headers=h_cbc)).json()
    assert len(cbc_schemes) == 1
    assert cbc_schemes[0]["bands"][0]["grade"] == "EE1"
    assert cbc_schemes[0]["bands"][0]["points"] == 8.0

    kcse_schemes = (await client.get("/api/v1/grading/schemes", headers=h_kcse)).json()
    assert len(kcse_schemes) == 1
    assert kcse_schemes[0]["bands"][0]["grade"] == "A"
    assert kcse_schemes[0]["bands"][0]["points"] == 12.0

    # 2. Setup term, stream, subjects, and 3 students in Kilimani CBC
    years = (await client.get("/api/v1/academics/years", headers=h_cbc)).json()
    term_id = years[0]["terms"][0]["id"]
    grades = (await client.get("/api/v1/academics/grade-levels", headers=h_cbc)).json()
    stream_id = grades[2]["streams"][0]["id"]
    subjects = (await client.get("/api/v1/academics/subjects", headers=h_cbc)).json()
    math = next(s for s in subjects if s["code"] == "MATH")
    eng = next(s for s in subjects if s["code"] == "ENG")

    s1 = (
        await client.post(
            "/api/v1/students",
            headers=h_cbc,
            json={
                "first_name": "Brian",
                "last_name": "Mwangi",
                "gender": "male",
                "boarding_status": "day",
                "stream_id": stream_id,
            },
        )
    ).json()
    s2 = (
        await client.post(
            "/api/v1/students",
            headers=h_cbc,
            json={
                "first_name": "Linet",
                "last_name": "Otieno",
                "gender": "female",
                "boarding_status": "boarding",
                "stream_id": stream_id,
            },
        )
    ).json()
    s3 = (
        await client.post(
            "/api/v1/students",
            headers=h_cbc,
            json={
                "first_name": "Caleb",
                "last_name": "Mutua",
                "gender": "male",
                "boarding_status": "boarding",
                "stream_id": stream_id,
            },
        )
    ).json()

    # Opt s3 OUT of English -> must be excluded from English marksheet!
    opt_out = await client.put(
        f"/api/v1/students/{s3['id']}/subjects/{eng['id']}",
        headers=h_cbc,
        json={"is_taking": False, "reason": "Exempted elective"},
    )
    assert opt_out.status_code == 200, opt_out.text

    # 3. Create 2 weighted exam cycles: CAT 1 (30%, /30) & End-Term (70%, /100)
    cat1 = (
        await client.post(
            "/api/v1/grading/exams",
            headers=h_cbc,
            json={
                "term_id": term_id,
                "name": "CAT 1",
                "exam_type": "cat",
                "weight_percent": 30,
                "max_score": 30,
            },
        )
    ).json()
    endterm = (
        await client.post(
            "/api/v1/grading/exams",
            headers=h_cbc,
            json={
                "term_id": term_id,
                "name": "End-Term Exam",
                "exam_type": "endterm",
                "weight_percent": 70,
                "max_score": 100,
            },
        )
    ).json()

    # Verify English marksheet automatically excludes s3
    eng_ms = (
        await client.get(
            f"/api/v1/grading/marksheet?exam_cycle_id={cat1['id']}&stream_id={stream_id}&subject_id={eng['id']}",
            headers=h_cbc,
        )
    ).json()
    assert eng_ms["excluded_exempt_count"] == 1
    assert {r["student_id"] for r in eng_ms["rows"]} == {s1["id"], s2["id"]}

    # 4. Bulk enter marks for CAT 1 & End-Term (Brian improves, Linet leads, Caleb steady)
    r1 = await client.put(
        "/api/v1/grading/marksheet/bulk",
        headers=h_cbc,
        json={
            "exam_cycle_id": cat1["id"],
            "stream_id": stream_id,
            "subject_id": math["id"],
            "entries": [
                {"student_id": s1["id"], "raw_score": 21},  # 70% (ME1, 6pts)
                {"student_id": s2["id"], "raw_score": 27},  # 90% (EE1, 8pts)
                {"student_id": s3["id"], "raw_score": 18},  # 60% (ME1, 6pts)
            ],
        },
    )
    assert r1.status_code == 200, r1.text
    assert r1.json()["summary"]["mean_percentage"] == 73.33

    r2 = await client.put(
        "/api/v1/grading/marksheet/bulk",
        headers=h_cbc,
        json={
            "exam_cycle_id": endterm["id"],
            "stream_id": stream_id,
            "subject_id": math["id"],
            "entries": [
                {"student_id": s1["id"], "raw_score": 92},  # 92% (EE1, 8pts) -> +2 pts dev!
                {"student_id": s2["id"], "raw_score": 94},  # 94% (EE1, 8pts) -> 0 dev
                {"student_id": s3["id"], "raw_score": 55},  # 55% (ME2, 5pts) -> -1 pt dev
            ],
        },
    )
    assert r2.status_code == 200, r2.text

    # Verify Student Profile `scores` synced automatically!
    s1_profile = (await client.get(f"/api/v1/students/{s1['id']}", headers=h_cbc)).json()
    assert any(
        sc["assessment_name"] == "End-Term Exam" and sc["grade_label"] == "EE1"
        for sc in s1_profile["scores"]
    )

    # 5. Merit List & Deviation Analysis (End-Term vs CAT 1)
    merit = (
        await client.get(
            f"/api/v1/grading/merit-list?term_id={term_id}&exam_cycle_id={endterm['id']}&compare_exam_id={cat1['id']}",
            headers=h_cbc,
        )
    ).json()
    assert merit["total_students"] == 3
    assert merit["rows"][0]["student_id"] == s2["id"]  # Linet #1 (94%)
    assert merit["rows"][0]["overall_rank"] == 1
    brian_row = next(r for r in merit["rows"] if r["student_id"] == s1["id"])
    assert brian_row["deviation"] == 2.0  # 8.0 - 6.0 = +2.0 points!
    caleb_row = next(r for r in merit["rows"] if r["student_id"] == s3["id"])
    assert caleb_row["deviation"] == -1.0  # 5.0 - 6.0 = -1.0 points!

    # Boarding filter returns only boarding learners (s2 & s3)
    merit_boarding = (
        await client.get(
            f"/api/v1/grading/merit-list?term_id={term_id}&exam_cycle_id={endterm['id']}&boarding_status=boarding",
            headers=h_cbc,
        )
    ).json()
    assert {r["student_id"] for r in merit_boarding["rows"]} == {s2["id"], s3["id"]}

    # 6. Subject Analysis
    sa = (
        await client.get(
            f"/api/v1/grading/subject-analysis?term_id={term_id}&exam_cycle_id={endterm['id']}",
            headers=h_cbc,
        )
    ).json()
    assert len(sa["subjects"]) == 1
    assert sa["subjects"][0]["subject_code"] == "MATH"
    assert sa["subjects"][0]["grade_distribution"]["EE1"] == 2
    assert sa["subjects"][0]["grade_distribution"]["ME2"] == 1

    # 7. Official Report Card + Remarks + Parent Scoping (linked gets 200, unlinked gets 403)
    remarks_resp = await client.put(
        f"/api/v1/grading/report-card/{s1['id']}/remarks",
        headers=h_cbc,
        json={
            "term_id": term_id,
            "class_teacher_remark": "Remarkable jump from CAT 1 to End-Term!",
            "principal_remark": "Keep shining Brian.",
            "competencies": {"Communication & Collaboration": "EE1"},
        },
    )
    assert remarks_resp.status_code == 200, remarks_resp.text
    rc = remarks_resp.json()
    assert rc["class_teacher_remark"] == "Remarkable jump from CAT 1 to End-Term!"
    assert rc["competencies"]["Communication & Collaboration"] == "EE1"
    # Weighted Math score: 0.3*70 + 0.7*92 = 21 + 64.4 = 85.4% (EE2)
    math_row = next(r for r in rc["subjects"] if r["subject_code"] == "MATH")
    assert math_row["weighted_percentage"] == 85.4
    assert math_row["grade_label"] == "EE2"

    # Link a Parent ONLY to s1
    link_resp = await client.post(
        f"/api/v1/students/{s1['id']}/guardians",
        headers=h_cbc,
        json={
            "email": "grace.parent@kilimani.ac.ke",
            "phone": "+254712999888",
            "full_name": "Grace Parent",
            "password": "ParentPass123!",
            "relationship_type": "mother",
            "is_primary": True,
        },
    )
    assert link_resp.status_code == 201, link_resp.text

    tok_parent = await _login(client, "0712999888", "ParentPass123!")
    h_parent = {"Authorization": f"Bearer {tok_parent}", "X-School-Id": cbc_school}

    # Parent CAN view linked child's report card
    p_ok = await client.get(
        f"/api/v1/grading/report-card/{s1['id']}?term_id={term_id}", headers=h_parent
    )
    assert p_ok.status_code == 200
    # Parent CANNOT view another child's report card (403)
    p_forbid = await client.get(
        f"/api/v1/grading/report-card/{s2['id']}?term_id={term_id}", headers=h_parent
    )
    assert p_forbid.status_code == 403
    # Parent CANNOT access staff marksheet (403)
    p_ms_forbid = await client.get(
        f"/api/v1/grading/marksheet?exam_cycle_id={cat1['id']}&stream_id={stream_id}&subject_id={math['id']}",
        headers=h_parent,
    )
    assert p_ms_forbid.status_code == 403

    # 8. Printable/Uploadable CAT + Google Doc Studio + Marking Scheme stripped for Parents!
    fake_pdf = "data:application/pdf;base64," + base64.b64encode(b"%PDF-1.4 exam").decode()
    cat_create = await client.post(
        "/api/v1/learning/assessments",
        headers=h_cbc,
        json={
            "subject_id": math["id"],
            "title": "Term 1 Printable Math CAT",
            "paper_code": "121/1",
            "department_name": "Department of Mathematics",
            "google_doc_url": "https://docs.google.com/document/d/abc123XYZ/edit",
            "attachment_name": "term1-math-cat.pdf",
            "attachment_data_url": fake_pdf,
            "marking_scheme_markdown": "CONFIDENTIAL: Q1 = 42 (M1 A1)",
            "duration_minutes": 60,
            "total_marks": 50,
            "questions": [],
        },
    )
    assert cat_create.status_code == 201, cat_create.text
    cat_id = cat_create.json()["id"]
    assert cat_create.json()["marking_scheme_markdown"] == "CONFIDENTIAL: Q1 = 42 (M1 A1)"
    assert cat_create.json()["has_attachment"] is True

    # Parent fetching the CAT must NOT see the confidential marking scheme!
    parent_cat = (
        await client.get(f"/api/v1/learning/assessments/{cat_id}", headers=h_parent)
    ).json()
    assert parent_cat["marking_scheme_markdown"] is None
    assert parent_cat["attachment_name"] == "term1-math-cat.pdf"

    # Teacher updates Google Doc URL via PATCH
    patch_resp = await client.patch(
        f"/api/v1/learning/assessments/{cat_id}",
        headers=h_cbc,
        json={"google_doc_url": "https://docs.google.com/document/d/updated999/edit"},
    )
    assert patch_resp.status_code == 200
    assert "updated999" in patch_resp.json()["google_doc_url"]
