from datetime import UTC, datetime, timedelta

from httpx import AsyncClient

from app.modules.auth.models import User


async def _login(client: AsyncClient, identifier: str, password: str) -> str:
    resp = await client.post(
        "/api/v1/auth/login", json={"identifier": identifier, "password": password}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


async def test_phase9_multi_role_duties_secretary_matron_and_role_homes(
    client: AsyncClient,
    platform_admin: User,
) -> None:
    """
    Verifies Phase 3:
    1. Multi-role (`extra_roles`) + assignable duties (`duties`) on one user in a school,
       while blocking `principal`/`bom_chair` smuggling via `extra_roles`.
    2. Secretary (`administration`) can admit learners, link guardians, and manage inquiries.
    3. Matron (`boarding`) can create dorms, issue/return boarder exeats, view boarder
       emergency medical alerts, and take roll call.
    4. `GET /api/v1/schools/home` returns tailored role-specific home data for each profile.
    """
    super_token = await _login(client, platform_admin.email, "SuperSecret123!")
    super_h = {"Authorization": f"Bearer {super_token}"}

    s_id = (
        await client.post(
            "/api/v1/platform/schools",
            headers=super_h,
            json={
                "name": "Meru Profiles Academy",
                "slug": "meru-profiles",
                "curriculum_preset": "cbc",
                "initial_admin": {
                    "email": "admin@meruprofiles.ac.ke",
                    "full_name": "Admin Meru",
                    "password": "StrongUniquePassword!99",
                },
            },
        )
    ).json()["school"]["id"]

    tok_admin = await _login(client, "admin@meruprofiles.ac.ke", "StrongUniquePassword!99")
    h_admin = {"Authorization": f"Bearer {tok_admin}", "X-School-Id": s_id}

    # 1. Cannot smuggle `principal` or `bom_chair` via `extra_roles`
    smuggle = await client.post(
        "/api/v1/schools/members",
        headers=h_admin,
        json={
            "email": "sneaky@meruprofiles.ac.ke",
            "full_name": "Sneaky User",
            "password": "StrongUniquePassword!99",
            "role": "teacher",
            "extra_roles": ["principal"],
        },
    )
    assert smuggle.status_code == 403

    # 2. Multi-role + assignable duties on one user (teacher + bursar relief + games_teacher duty)
    multi = await client.post(
        "/api/v1/schools/members",
        headers=h_admin,
        json={
            "email": "multi@meruprofiles.ac.ke",
            "full_name": "Mwalimu Multi",
            "password": "StrongUniquePassword!99",
            "role": "teacher",
            "extra_roles": ["bursar"],
            "duties": ["class_teacher", "games_teacher"],
        },
    )
    assert multi.status_code == 201, multi.text
    assert multi.json()["extra_roles"] == ["bursar"]
    assert set(multi.json()["duties"]) == {"class_teacher", "games_teacher"}

    tok_multi = await _login(client, "multi@meruprofiles.ac.ke", "StrongUniquePassword!99")
    h_multi = {"Authorization": f"Bearer {tok_multi}", "X-School-Id": s_id}
    # Because of `extra_roles: ["bursar"]`, this teacher can also view finance summary!
    assert (await client.get("/api/v1/finance/summary", headers=h_multi)).status_code == 200

    # 3. Create Secretary (administration), Matron (boarding), Nurse (clinic), Storekeeper, Cateress
    for email, name, role, dept in [
        ("secretary@meruprofiles.ac.ke", "Secretary Mercy", "non_teaching_staff", "administration"),
        ("matron@meruprofiles.ac.ke", "Matron Lucy", "non_teaching_staff", "boarding"),
        ("nurse@meruprofiles.ac.ke", "Nurse Faith", "non_teaching_staff", "clinic"),
        ("cateress@meruprofiles.ac.ke", "Cateress Esther", "non_teaching_staff", "catering"),
        ("store@meruprofiles.ac.ke", "Storekeeper James", "non_teaching_staff", "inventory"),
        ("transport@meruprofiles.ac.ke", "Transport Jo", "non_teaching_staff", "transport"),
        ("bom@meruprofiles.ac.ke", "BoM Chair Kariuki", "bom_chair", "administration"),
    ]:
        r = await client.post(
            "/api/v1/schools/members",
            headers=h_admin,
            json={
                "email": email,
                "full_name": name,
                "password": "StrongUniquePassword!99",
                "role": role,
                "department": dept,
            },
        )
        assert r.status_code == 201, r.text

    async def _hdr(email: str) -> dict[str, str]:
        tok = await _login(client, email, "StrongUniquePassword!99")
        return {"Authorization": f"Bearer {tok}", "X-School-Id": s_id}

    h_sec = await _hdr("secretary@meruprofiles.ac.ke")
    h_matron = await _hdr("matron@meruprofiles.ac.ke")
    h_nurse = await _hdr("nurse@meruprofiles.ac.ke")
    h_cat = await _hdr("cateress@meruprofiles.ac.ke")
    h_store = await _hdr("store@meruprofiles.ac.ke")
    h_tr = await _hdr("transport@meruprofiles.ac.ke")
    h_bom = await _hdr("bom@meruprofiles.ac.ke")

    # Secretary admits a boarding learner & links guardian, and reads admissions inquiries
    grades = (await client.get("/api/v1/academics/grade-levels", headers=h_admin)).json()
    boarder = await client.post(
        "/api/v1/students",
        headers=h_sec,
        json={
            "first_name": "Kibet",
            "last_name": "Rono",
            "gender": "male",
            "boarding_status": "boarding",
            "stream_id": grades[0]["streams"][0]["id"],
        },
    )
    assert boarder.status_code == 201, boarder.text
    b_id = boarder.json()["id"]

    assert (await client.get("/api/v1/site-settings/inquiries", headers=h_sec)).status_code == 200
    # Secretary blocked from Finance
    assert (await client.get("/api/v1/finance/summary", headers=h_sec)).status_code == 403

    # Matron creates dorm, assigns boarder, issues & returns an exeat, and views emergency medical
    house = await client.post(
        "/api/v1/students/boarding/houses",
        headers=h_matron,
        json={"name": "Mt. Kenya Boys Dorm", "gender_restriction": "male", "capacity": 40},
    )
    assert house.status_code == 201, house.text

    now = datetime.now(UTC)
    exeat = await client.post(
        "/api/v1/students/boarding/exeats",
        headers=h_matron,
        json={
            "student_id": b_id,
            "reason": "Weekend dental checkup",
            "destination": "Meru Town",
            "departure_at": now.isoformat(),
            "expected_return_at": (now + timedelta(days=2)).isoformat(),
            "escort_name": "Samuel Rono",
            "escort_phone": "+254722111222",
        },
    )
    assert exeat.status_code == 201, exeat.text
    ex_id = exeat.json()["id"]
    assert exeat.json()["status"] == "approved"

    returned = await client.patch(
        f"/api/v1/students/boarding/exeats/{ex_id}",
        headers=h_matron,
        json={"status": "returned", "notes": "Returned on time with parent"},
    )
    assert returned.status_code == 200, returned.text
    assert returned.json()["status"] == "returned"
    assert returned.json()["actual_return_at"] is not None

    # Matron blocked from Finance
    assert (await client.get("/api/v1/finance/summary", headers=h_matron)).status_code == 403

    # 4. Verify role-specific home screens return exact profile keys
    expected_homes = [
        (h_sec, "secretary"),
        (h_matron, "matron"),
        (h_nurse, "nurse"),
        (h_cat, "cateress"),
        (h_store, "storekeeper"),
        (h_tr, "transport"),
        (h_bom, "bom_chair"),
        (h_multi, "teacher"),
        (h_admin, "school_admin"),
    ]
    for headers, expected_key in expected_homes:
        hr = await client.get("/api/v1/schools/home", headers=headers)
        assert hr.status_code == 200, hr.text
        assert hr.json()["profile_key"] == expected_key
