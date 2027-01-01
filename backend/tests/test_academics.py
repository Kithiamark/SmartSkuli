from httpx import AsyncClient

from app.modules.auth.models import User


async def _login(client: AsyncClient, email: str, password: str) -> str:
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


async def _onboard_school(
    client: AsyncClient,
    admin_token: str,
    *,
    name: str,
    slug: str,
    preset: str,
    school_admin_email: str,
    school_admin_name: str,
) -> str:
    resp = await client.post(
        "/api/v1/platform/schools",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "name": name,
            "slug": slug,
            "curriculum_preset": preset,
            "initial_admin": {
                "email": school_admin_email,
                "full_name": school_admin_name,
                "password": "Password123!",
            },
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["school"]["id"]


async def test_cbc_and_844_auto_bootstrap_and_idempotency(
    client: AsyncClient,
    platform_admin: User,
) -> None:
    super_token = await _login(client, platform_admin.email, "SuperSecret123!")

    cbc_school_id = await _onboard_school(
        client,
        super_token,
        name="Greenhills CBC Academy",
        slug="greenhills-cbc",
        preset="cbc",
        school_admin_email="admin@greenhills.ac.ke",
        school_admin_name="Amina Ochieng",
    )
    kcse_school_id = await _onboard_school(
        client,
        super_token,
        name="St. Joseph's 8-4-4 High",
        slug="st-josephs-844",
        preset="844",
        school_admin_email="admin@stjosephs.ac.ke",
        school_admin_name="Brian Kamau",
    )

    amina_token = await _login(client, "admin@greenhills.ac.ke", "Password123!")
    amina_headers = {"Authorization": f"Bearer {amina_token}", "X-School-Id": cbc_school_id}

    # CBC school gets 1 year (3 terms), 11 grade levels (PP1..Grade 9), 9 subjects
    years = (await client.get("/api/v1/academics/years", headers=amina_headers)).json()
    assert len(years) == 1
    assert years[0]["is_current"] is True
    assert len(years[0]["terms"]) == 3
    assert years[0]["terms"][0]["is_current"] is True

    grades = (await client.get("/api/v1/academics/grade-levels", headers=amina_headers)).json()
    assert len(grades) == 11
    assert grades[0]["code"] == "PP1"
    assert grades[-1]["code"] == "G9"
    assert grades[0]["streams"][0]["name"] == "East"

    subjects = (await client.get("/api/v1/academics/subjects", headers=amina_headers)).json()
    assert len(subjects) == 9

    # Re-running bootstrap is completely idempotent
    rerun = await client.post("/api/v1/academics/bootstrap-preset", headers=amina_headers)
    assert rerun.status_code == 200
    assert rerun.json()["grade_levels_created"] == 0
    assert rerun.json()["streams_created"] == 0
    assert rerun.json()["subjects_created"] == 0

    # 8-4-4 school gets Form 1..4 & 11 KCSE subjects, strictly isolated from CBC school
    brian_token = await _login(client, "admin@stjosephs.ac.ke", "Password123!")
    brian_headers = {"Authorization": f"Bearer {brian_token}", "X-School-Id": kcse_school_id}
    kcse_grades = (await client.get("/api/v1/academics/grade-levels", headers=brian_headers)).json()
    assert [g["code"] for g in kcse_grades] == ["F1", "F2", "F3", "F4"]
    kcse_subjects = (await client.get("/api/v1/academics/subjects", headers=brian_headers)).json()
    assert len(kcse_subjects) == 11


async def test_year_term_switching_stream_assignments_rbac_and_isolation(
    client: AsyncClient,
    platform_admin: User,
) -> None:
    super_token = await _login(client, platform_admin.email, "SuperSecret123!")

    school_a_id = await _onboard_school(
        client,
        super_token,
        name="Savannah Junior School",
        slug="savannah-junior",
        preset="cbc",
        school_admin_email="head@savannah.ac.ke",
        school_admin_name="Grace Wanjiku",
    )
    school_b_id = await _onboard_school(
        client,
        super_token,
        name="Highland High",
        slug="highland-high",
        preset="844",
        school_admin_email="head@highland.ac.ke",
        school_admin_name="David Mwangi",
    )

    grace_token = await _login(client, "head@savannah.ac.ke", "Password123!")
    grace_headers = {"Authorization": f"Bearer {grace_token}", "X-School-Id": school_a_id}

    david_token = await _login(client, "head@highland.ac.ke", "Password123!")
    david_headers = {"Authorization": f"Bearer {david_token}", "X-School-Id": school_b_id}

    # Add a Teacher and a Student to School A
    teacher_resp = await client.post(
        "/api/v1/schools/members",
        headers=grace_headers,
        json={
            "email": "teacher@savannah.ac.ke",
            "full_name": "Peter Njoroge",
            "password": "Password123!",
            "role": "teacher",
        },
    )
    assert teacher_resp.status_code == 201
    teacher_membership_id = teacher_resp.json()["membership_id"]

    student_resp = await client.post(
        "/api/v1/schools/members",
        headers=grace_headers,
        json={
            "email": "student@savannah.ac.ke",
            "full_name": "Faith Mutua",
            "password": "Password123!",
            "role": "student",
        },
    )
    assert student_resp.status_code == 201
    student_membership_id = student_resp.json()["membership_id"]

    # Invalid academic year date range rejected (422)
    bad_year = await client.post(
        "/api/v1/academics/years",
        headers=grace_headers,
        json={
            "name": "2027",
            "start_date": "2027-11-20",
            "end_date": "2027-01-05",
        },
    )
    assert bad_year.status_code == 422

    # Create 2027 year and mark it current -> 2026 automatically becomes non-current
    y2027_resp = await client.post(
        "/api/v1/academics/years",
        headers=grace_headers,
        json={
            "name": "2027",
            "start_date": "2027-01-04",
            "end_date": "2027-11-19",
            "is_current": True,
        },
    )
    assert y2027_resp.status_code == 201
    y2027_id = y2027_resp.json()["id"]

    years_now = (await client.get("/api/v1/academics/years", headers=grace_headers)).json()
    current_years = [y["name"] for y in years_now if y["is_current"]]
    assert current_years == ["2027"]

    # Add a term under 2027 and mark it current
    t1_2027 = await client.post(
        f"/api/v1/academics/years/{y2027_id}/terms",
        headers=grace_headers,
        json={
            "name": "Term 1",
            "term_number": 1,
            "start_date": "2027-01-04",
            "end_date": "2027-04-02",
            "is_current": True,
        },
    )
    assert t1_2027.status_code == 201
    assert t1_2027.json()["is_current"] is True

    # Add a West stream under Grade 7 with Peter as Class Teacher
    grades = (await client.get("/api/v1/academics/grade-levels", headers=grace_headers)).json()
    grade7 = next(g for g in grades if g["code"] == "G7")

    # Reject assigning a student as class teacher
    bad_stream = await client.post(
        "/api/v1/academics/streams",
        headers=grace_headers,
        json={
            "grade_level_id": grade7["id"],
            "name": "West",
            "capacity": 35,
            "class_teacher_membership_id": student_membership_id,
        },
    )
    assert bad_stream.status_code == 400

    west_stream_resp = await client.post(
        "/api/v1/academics/streams",
        headers=grace_headers,
        json={
            "grade_level_id": grade7["id"],
            "name": "West",
            "capacity": 35,
            "class_teacher_membership_id": teacher_membership_id,
        },
    )
    assert west_stream_resp.status_code == 201
    west_stream = west_stream_resp.json()
    assert west_stream["class_teacher_name"] == "Peter Njoroge"

    # Add a custom subject (French) and assign Peter to teach French in Grade 7 West (2027)
    french_resp = await client.post(
        "/api/v1/academics/subjects",
        headers=grace_headers,
        json={"name": "French", "code": "fre", "category": "elective"},
    )
    assert french_resp.status_code == 201
    french = french_resp.json()
    assert french["code"] == "FRE"

    assign_resp = await client.post(
        "/api/v1/academics/stream-subjects",
        headers=grace_headers,
        json={
            "academic_year_id": y2027_id,
            "stream_id": west_stream["id"],
            "subject_id": french["id"],
            "teacher_membership_id": teacher_membership_id,
        },
    )
    assert assign_resp.status_code == 201, assign_resp.text
    assigned = assign_resp.json()
    assert assigned["stream_label"] == "Grade 7 West"
    assert assigned["teacher_name"] == "Peter Njoroge"

    # Cross-tenant safety: School B admin CANNOT reference School A's grade level or teacher
    cross_tenant_stream = await client.post(
        "/api/v1/academics/streams",
        headers=david_headers,
        json={"grade_level_id": grade7["id"], "name": "Hacked"},
    )
    assert cross_tenant_stream.status_code == 404

    # RBAC: Teacher Peter can READ assignments, but CANNOT create a subject (403)
    peter_token = await _login(client, "teacher@savannah.ac.ke", "Password123!")
    peter_headers = {"Authorization": f"Bearer {peter_token}", "X-School-Id": school_a_id}

    peter_read = await client.get(
        f"/api/v1/academics/stream-subjects?academic_year_id={y2027_id}",
        headers=peter_headers,
    )
    assert peter_read.status_code == 200
    assert len(peter_read.json()) == 1

    peter_write = await client.post(
        "/api/v1/academics/subjects",
        headers=peter_headers,
        json={"name": "German", "code": "GER"},
    )
    assert peter_write.status_code == 403

    # Bulk assign all core subjects to Grade 7 West (idempotent!)
    bulk1 = await client.post(
        "/api/v1/academics/stream-subjects/bulk-assign-core",
        headers=grace_headers,
        json={"academic_year_id": y2027_id, "stream_id": west_stream["id"]},
    )
    assert bulk1.status_code == 200
    assert bulk1.json()["assignments_created"] == 8  # 8 core CBC subjects
    assert bulk1.json()["streams_affected"] == 1

    bulk2 = await client.post(
        "/api/v1/academics/stream-subjects/bulk-assign-core",
        headers=grace_headers,
        json={"academic_year_id": y2027_id, "stream_id": west_stream["id"]},
    )
    assert bulk2.status_code == 200
    assert bulk2.json()["assignments_created"] == 0

    # Delete a mistaken allocation
    del_alloc = await client.delete(
        f"/api/v1/academics/stream-subjects/{assigned['id']}",
        headers=grace_headers,
    )
    assert del_alloc.status_code == 204

    # Syllabus Topics: CBC bootstrap created starter topics, plus custom CRUD & tenant isolation
    topics = (
        await client.get(
            f"/api/v1/academics/topics?grade_level_id={grade7['id']}",
            headers=grace_headers,
        )
    ).json()
    assert len(topics) >= 9

    new_topic = await client.post(
        "/api/v1/academics/topics",
        headers=grace_headers,
        json={
            "grade_level_id": grade7["id"],
            "subject_id": french["id"],
            "term_number": 1,
            "topic_order": 1,
            "strand_code": "FR-1.1",
            "title": "Greetings & Introductions",
        },
    )
    assert new_topic.status_code == 201
    topic_id = new_topic.json()["id"]
    assert new_topic.json()["strand_code"] == "FR-1.1"

    # Cross-tenant safety: School B cannot delete School A's topic
    cross_del = await client.delete(
        f"/api/v1/academics/topics/{topic_id}",
        headers=david_headers,
    )
    assert cross_del.status_code == 404

    del_topic = await client.delete(
        f"/api/v1/academics/topics/{topic_id}",
        headers=grace_headers,
    )
    assert del_topic.status_code == 204
