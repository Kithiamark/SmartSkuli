from httpx import AsyncClient

from app.modules.auth.models import User


async def _login(client: AsyncClient, identifier: str, password: str) -> str:
    resp = await client.post(
        "/api/v1/auth/login", json={"identifier": identifier, "password": password}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


async def test_learning_resources_shared_vs_private_cats_autograde_manual_grade_and_mastery(
    client: AsyncClient,
    platform_admin: User,
) -> None:
    super_token = await _login(client, platform_admin.email, "SuperSecret123!")
    super_h = {"Authorization": f"Bearer {super_token}"}

    # Onboard two CBC schools: School A & School B
    s_a = (
        await client.post(
            "/api/v1/platform/schools",
            headers=super_h,
            json={
                "name": "Savannah Academy",
                "slug": "savannah-academy",
                "curriculum_preset": "cbc",
                "initial_admin": {
                    "email": "admin@savannah.ac.ke",
                    "full_name": "Grace Admin",
                    "password": "Password123!",
                },
            },
        )
    ).json()["school"]["id"]
    s_b = (
        await client.post(
            "/api/v1/platform/schools",
            headers=super_h,
            json={
                "name": "Highland Academy",
                "slug": "highland-academy",
                "curriculum_preset": "cbc",
                "initial_admin": {
                    "email": "admin@highland.ac.ke",
                    "full_name": "John Admin",
                    "password": "Password123!",
                },
            },
        )
    ).json()["school"]["id"]

    tok_a = await _login(client, "admin@savannah.ac.ke", "Password123!")
    tok_b = await _login(client, "admin@highland.ac.ke", "Password123!")
    h_a = {"Authorization": f"Bearer {tok_a}", "X-School-Id": s_a}
    h_b = {"Authorization": f"Bearer {tok_b}", "X-School-Id": s_b}
    super_h_a = {"Authorization": f"Bearer {super_token}", "X-School-Id": s_a}

    subjects_a = (await client.get("/api/v1/academics/subjects", headers=h_a)).json()
    math_a = next(s for s in subjects_a if s["code"] == "MATH")

    # 1. School A publishes a private study note -> invisible to School B!
    priv_resp = await client.post(
        "/api/v1/learning/resources",
        headers=h_a,
        json={
            "subject_id": math_a["id"],
            "resource_type": "study_note",
            "title": "Savannah Private Algebra Sheet",
            "content_markdown": "Private worksheet",
        },
    )
    assert priv_resp.status_code == 201, priv_resp.text

    # School admin cannot publish to saas_shared (403)
    forbidden_shared = await client.post(
        "/api/v1/learning/resources",
        headers=h_a,
        json={
            "subject_id": math_a["id"],
            "visibility": "saas_shared",
            "title": "Unauthorized Shared Note",
        },
    )
    assert forbidden_shared.status_code == 403

    # Platform Admin publishes a saas_shared note -> visible to BOTH School A & School B!
    shared_resp = await client.post(
        "/api/v1/learning/resources",
        headers=super_h_a,
        json={
            "subject_id": math_a["id"],
            "visibility": "saas_shared",
            "resource_type": "past_paper",
            "title": "National CBC Math Revision Paper 2025",
            "exam_year": 2025,
        },
    )
    assert shared_resp.status_code == 201, shared_resp.text

    res_a = (await client.get("/api/v1/learning/resources", headers=h_a)).json()
    res_b = (await client.get("/api/v1/learning/resources", headers=h_b)).json()
    assert {r["title"] for r in res_a} == {
        "Savannah Private Algebra Sheet",
        "National CBC Math Revision Paper 2025",
    }
    assert {r["title"] for r in res_b} == {"National CBC Math Revision Paper 2025"}

    # 2. Admit 2 students in School A and link a Parent to Student 1 ONLY
    grades_a = (await client.get("/api/v1/academics/grade-levels", headers=h_a)).json()
    stream_a = grades_a[2]["streams"][0]["id"]
    stu1 = (
        await client.post(
            "/api/v1/students",
            headers=h_a,
            json={"first_name": "Brian", "last_name": "Mwangi", "stream_id": stream_a},
        )
    ).json()
    stu2 = (
        await client.post(
            "/api/v1/students",
            headers=h_a,
            json={"first_name": "Linet", "last_name": "Chebet", "stream_id": stream_a},
        )
    ).json()

    await client.post(
        f"/api/v1/students/{stu1['id']}/guardians",
        headers=h_a,
        json={
            "email": "parent.brian@example.com",
            "full_name": "Grace Mwangi",
            "phone": "+254712999888",
            "password": "ParentPass123!",
            "relationship_type": "mother",
            "is_primary": True,
        },
    )

    # 3. Create a mixed CAT (2 MCQs + 1 Short Answer) with gradebook sync enabled
    cat_resp = await client.post(
        "/api/v1/learning/assessments",
        headers=h_a,
        json={
            "subject_id": math_a["id"],
            "topic_title": "Integers & Fractions",
            "title": "Term 1 Math CAT 2",
            "assessment_type": "cat",
            "duration_minutes": 20,
            "sync_to_gradebook": True,
            "questions": [
                {
                    "question_type": "mcq",
                    "prompt": "What is -5 + 8?",
                    "options": [{"key": "A", "text": "3"}, {"key": "B", "text": "-3"}],
                    "correct_option": "A",
                    "explanation": "8 - 5 = 3",
                    "marks": 2,
                    "topic_tag": "Integers",
                },
                {
                    "question_type": "mcq",
                    "prompt": "What is 1/2 + 1/4?",
                    "options": [{"key": "A", "text": "2/6"}, {"key": "B", "text": "3/4"}],
                    "correct_option": "B",
                    "explanation": "2/4 + 1/4 = 3/4",
                    "marks": 2,
                    "topic_tag": "Fractions",
                },
                {
                    "question_type": "short_answer",
                    "prompt": "Explain why multiplying two negative numbers gives a positive.",
                    "marks": 4,
                    "topic_tag": "Integers",
                },
            ],
        },
    )
    assert cat_resp.status_code == 201, cat_resp.text
    cat = cat_resp.json()
    q_int, q_frac, q_short = cat["questions"]

    # 4. Parent logs in by PHONE NUMBER -> cannot see answer keys on GET, blocked on stu2 (403)
    parent_tok = await _login(client, "0712999888", "ParentPass123!")
    parent_h = {"Authorization": f"Bearer {parent_tok}", "X-School-Id": s_a}

    parent_cat = (
        await client.get(f"/api/v1/learning/assessments/{cat['id']}", headers=parent_h)
    ).json()
    assert parent_cat["questions"][0]["correct_option"] is None

    blocked_sub = await client.post(
        f"/api/v1/learning/assessments/{cat['id']}/submit",
        headers=parent_h,
        json={
            "student_id": stu2["id"],
            "answers": [{"question_id": q_int["id"], "selected_option": "A"}],
        },
    )
    assert blocked_sub.status_code == 403

    # Parent submits for Brian: Integers MCQ right, Fractions MCQ wrong, Short Answer filled
    sub_resp = await client.post(
        f"/api/v1/learning/assessments/{cat['id']}/submit",
        headers=parent_h,
        json={
            "student_id": stu1["id"],
            "answers": [
                {"question_id": q_int["id"], "selected_option": "A"},
                {"question_id": q_frac["id"], "selected_option": "A"},
                {
                    "question_id": q_short["id"],
                    "text_answer": "Reversing direction twice is positive.",
                },
            ],
        },
    )
    assert sub_resp.status_code == 201, sub_resp.text
    sub = sub_resp.json()
    assert sub["auto_score"] == 2.0
    assert sub["status"] == "pending_manual_review"
    assert sub["answers_json"][q_frac["id"]]["explanation"] == "2/4 + 1/4 = 3/4"

    # 5. Teacher grades the short-answer question (4/4) -> total becomes 6/8 (75% · ME) & syncs!
    grade_resp = await client.patch(
        f"/api/v1/learning/submissions/{sub['id']}/grade",
        headers=h_a,
        json={
            "grades": [
                {
                    "question_id": q_short["id"],
                    "marks_awarded": 4,
                    "feedback": "Very clear number-line intuition!",
                }
            ]
        },
    )
    assert grade_resp.status_code == 200, grade_resp.text
    graded = grade_resp.json()
    assert graded["status"] == "graded"
    assert graded["total_score"] == 6.0
    assert graded["percentage"] == 75.0
    assert graded["synced_to_gradebook"] is True

    # Verify score synced right onto Brian's Student Profile & notified parent
    dossier = (await client.get(f"/api/v1/students/{stu1['id']}", headers=parent_h)).json()
    assert any(sc["assessment_name"] == "Term 1 Math CAT 2" for sc in dossier["scores"])

    # 6. Verify Topic Mastery Analytics separates Integers (100% Strong) vs Fractions (0% Weak)
    mastery = (
        await client.get(
            f"/api/v1/learning/analytics/mastery?student_id={stu1['id']}", headers=parent_h
        )
    ).json()
    assert mastery["total_submissions"] == 1
    assert any(t["topic_label"] == "Integers" for t in mastery["strong_topics"])
    assert any(t["topic_label"] == "Fractions" for t in mastery["weak_topics"])
