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


async def test_phase2_nemis_export_lifecycle_boarding_suspension_autostatus_and_clinic_privacy(
    client: AsyncClient,
    platform_admin: User,
) -> None:
    super_token = await _login(client, platform_admin.email, "SuperSecret123!")
    super_h = {"Authorization": f"Bearer {super_token}"}

    # 1. Onboard CBC School
    s_id = (
        await client.post(
            "/api/v1/platform/schools",
            headers=super_h,
            json={
                "name": "Nakuru CBC Academy",
                "slug": "nakuru-cbc",
                "curriculum_preset": "cbc",
                "initial_admin": {
                    "email": "admin@nakurucbc.ac.ke",
                    "full_name": "Admin Nakuru",
                    "password": "Password123!",
                },
            },
        )
    ).json()["school"]["id"]

    tok_admin = await _login(client, "admin@nakurucbc.ac.ke", "Password123!")
    h_admin = {"Authorization": f"Bearer {tok_admin}", "X-School-Id": s_id}

    # Add Clinic Nurse (non_teaching_staff, clinic) + Catering Staff (non_teaching_staff, catering)
    await client.post(
        "/api/v1/schools/members",
        headers=h_admin,
        json={
            "email": "nurse@nakurucbc.ac.ke",
            "full_name": "Nurse Mercy",
            "password": "Password123!",
            "role": "non_teaching_staff",
            "department": "clinic",
        },
    )
    await client.post(
        "/api/v1/schools/members",
        headers=h_admin,
        json={
            "email": "chef@nakurucbc.ac.ke",
            "full_name": "Chef John",
            "password": "Password123!",
            "role": "non_teaching_staff",
            "department": "catering",
        },
    )
    tok_nurse = await _login(client, "nurse@nakurucbc.ac.ke", "Password123!")
    tok_chef = await _login(client, "chef@nakurucbc.ac.ke", "Password123!")
    h_nurse = {"Authorization": f"Bearer {tok_nurse}", "X-School-Id": s_id}
    h_chef = {"Authorization": f"Bearer {tok_chef}", "X-School-Id": s_id}

    # 2. Admit a learner with Birth Cert + KNEC Assessment No + NEMIS UPI + Parent
    grades = (await client.get("/api/v1/academics/grade-levels", headers=h_admin)).json()
    stream_id = grades[2]["streams"][0]["id"]
    student = (
        await client.post(
            "/api/v1/students",
            headers=h_admin,
            json={
                "first_name": "Brian",
                "last_name": "Kamau",
                "gender": "male",
                "boarding_status": "boarding",
                "nemis_upi": "KE-UPI-990011",
                "birth_certificate_number": "004512389",
                "knec_assessment_number": "A00123456",
                "stream_id": stream_id,
            },
        )
    ).json()
    assert student["birth_certificate_number"] == "004512389"
    assert student["knec_assessment_number"] == "A00123456"

    await client.post(
        f"/api/v1/students/{student['id']}/guardians",
        headers=h_admin,
        json={
            "email": "kamau.parent@nakurucbc.ac.ke",
            "phone": "0712111222",
            "full_name": "Grace Kamau",
            "password": "ParentPass123!",
            "relationship_type": "mother",
            "is_primary": True,
        },
    )

    # 3. NEMIS Bulk Export (CSV and Excel .xlsx preserving leading zeros!)
    csv_resp = await client.get("/api/v1/students/exports/nemis?format=csv", headers=h_admin)
    assert csv_resp.status_code == 200
    assert "NEMIS UPI" in csv_resp.text
    assert "KE-UPI-990011" in csv_resp.text
    assert "004512389" in csv_resp.text

    xlsx_resp = await client.get("/api/v1/students/exports/nemis?format=xlsx", headers=h_admin)
    assert xlsx_resp.status_code == 200
    wb = load_workbook(io.BytesIO(xlsx_resp.content))
    ws = wb.active
    assert ws.cell(1, 2).value == "NEMIS UPI"
    assert ws.cell(2, 2).value == "KE-UPI-990011"
    assert ws.cell(2, 3).value == "004512389"

    # 4. Boarding Houses (gender restriction & bed allocation) + Standard Boarding Checklist
    girls_dorm = (
        await client.post(
            "/api/v1/students/boarding/houses",
            headers=h_admin,
            json={"name": "Mara Girls Dorm", "gender_restriction": "female", "capacity": 20},
        )
    ).json()
    boys_dorm = (
        await client.post(
            "/api/v1/students/boarding/houses",
            headers=h_admin,
            json={"name": "Mt. Kenya Boys", "gender_restriction": "male", "capacity": 30},
        )
    ).json()

    # Male student cannot be assigned to female-restricted dorm -> 400
    bad_assign = await client.put(
        f"/api/v1/students/{student['id']}/boarding/assign",
        headers=h_admin,
        json={"house_id": girls_dorm["id"], "bed_number": "G-01"},
    )
    assert bad_assign.status_code == 400

    ok_assign = await client.put(
        f"/api/v1/students/{student['id']}/boarding/assign",
        headers=h_admin,
        json={"house_id": boys_dorm["id"], "bed_number": "B-07"},
    )
    assert ok_assign.status_code == 200
    assert ok_assign.json()["bed_number"] == "B-07"

    preset_items = (
        await client.post(f"/api/v1/students/{student['id']}/checklists/preset", headers=h_admin)
    ).json()
    assert len(preset_items) >= 6
    chk_upd = await client.patch(
        f"/api/v1/students/{student['id']}/checklists/{preset_items[0]['id']}",
        headers=h_admin,
        json={"status": "submitted"},
    )
    assert chk_upd.status_code == 200
    assert chk_upd.json()["status"] == "submitted"

    # 5. Strict Clinic Privacy on Immunizations: Nurse CAN access (201/200), Catering CANNOT (403)
    imm_ok = await client.post(
        f"/api/v1/students/{student['id']}/immunizations",
        headers=h_nurse,
        json={
            "vaccine_name": "Tetanus Booster",
            "dose_label": "Dose 2",
            "administered_date": "2026-02-10",
            "provider_or_clinic": "Nakuru County Clinic",
        },
    )
    assert imm_ok.status_code == 201, imm_ok.text
    assert (
        await client.get(f"/api/v1/students/{student['id']}/immunizations", headers=h_chef)
    ).status_code == 403

    # 6. Suspension with effective dates -> auto-updates student.status = "suspended" + WhatsApp!
    susp = await client.post(
        f"/api/v1/students/{student['id']}/discipline",
        headers=h_admin,
        json={
            "category": "suspension",
            "severity": "high",
            "title": "Two-Week Suspension",
            "description": "Breach of boarding rules.",
            "effective_start_date": "2026-03-01",
            "effective_end_date": "2026-03-15",
        },
    )
    assert susp.status_code == 201, susp.text
    assert susp.json()["auto_updated_student_status"] is True
    assert susp.json()["effective_end_date"] == "2026-03-15"

    refreshed = (await client.get(f"/api/v1/students/{student['id']}", headers=h_admin)).json()
    assert refreshed["status"] == "suspended"

    # Verify WhatsApp suspension alert was logged
    wa_logs = (await client.get("/api/v1/notifications/whatsapp-logs", headers=h_admin)).json()
    assert any("2026-03-15" in log["message_body"] for log in wa_logs)

    # 7. Lifecycle: Reinstate -> Class Repeat -> Graduation
    await client.post(
        f"/api/v1/students/{student['id']}/lifecycle",
        headers=h_admin,
        json={"event_type": "reinstatement", "reason": "Returned after suspension with parent"},
    )
    assert (await client.get(f"/api/v1/students/{student['id']}", headers=h_admin)).json()[
        "status"
    ] == "active"

    grad = await client.post(
        f"/api/v1/students/{student['id']}/lifecycle",
        headers=h_admin,
        json={
            "event_type": "graduation",
            "graduation_year": 2026,
            "reason": "Completed Grade 9 KJSEA cohort",
        },
    )
    assert grad.status_code == 201, grad.text
    final_s = (await client.get(f"/api/v1/students/{student['id']}", headers=h_admin)).json()
    assert final_s["status"] == "graduated"
    assert final_s["graduation_year"] == 2026
    assert final_s["graduation_status"] == "graduated"
