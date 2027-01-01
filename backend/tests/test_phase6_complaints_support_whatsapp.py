from httpx import AsyncClient

from app.modules.auth.models import User


async def _login(client: AsyncClient, identifier: str, password: str) -> str:
    resp = await client.post(
        "/api/v1/auth/login", json={"identifier": identifier, "password": password}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


async def test_phase6_headmaster_only_complaints_evidence_support_and_whatsapp_broadcast(
    client: AsyncClient,
    platform_admin: User,
) -> None:
    super_token = await _login(client, platform_admin.email, "SuperSecret123!")
    super_h = {"Authorization": f"Bearer {super_token}"}

    # 1. Onboard school with School Admin, Headmaster (Principal), Senior Teacher, Teacher & Chef
    s_id = (
        await client.post(
            "/api/v1/platform/schools",
            headers=super_h,
            json={
                "name": "Mombasa Coastal Academy",
                "slug": "mombasa-coastal",
                "curriculum_preset": "cbc",
                "initial_admin": {
                    "email": "admin@mombasacoastal.ac.ke",
                    "full_name": "System Admin Mombasa",
                    "password": "Password123!",
                },
            },
        )
    ).json()["school"]["id"]

    tok_admin = await _login(client, "admin@mombasacoastal.ac.ke", "Password123!")
    h_admin = {"Authorization": f"Bearer {tok_admin}", "X-School-Id": s_id}

    for email, name, role, dept in [
        ("headmaster@mombasacoastal.ac.ke", "Headmaster Ali", "principal", "administration"),
        ("senior@mombasacoastal.ac.ke", "Senior Teacher Faith", "senior_teacher", "academics"),
        ("teacher@mombasacoastal.ac.ke", "Teacher Mwangi", "teacher", "academics"),
        ("chef@mombasacoastal.ac.ke", "Chef Juma", "non_teaching_staff", "catering"),
    ]:
        r = await client.post(
            "/api/v1/schools/members",
            headers=h_admin,
            json={
                "email": email,
                "full_name": name,
                "password": "Password123!",
                "role": role,
                "department": dept,
            },
        )
        assert r.status_code == 201, r.text

    tok_hm = await _login(client, "headmaster@mombasacoastal.ac.ke", "Password123!")
    tok_sr = await _login(client, "senior@mombasacoastal.ac.ke", "Password123!")
    tok_t = await _login(client, "teacher@mombasacoastal.ac.ke", "Password123!")
    tok_c = await _login(client, "chef@mombasacoastal.ac.ke", "Password123!")
    h_hm = {"Authorization": f"Bearer {tok_hm}", "X-School-Id": s_id}
    h_sr = {"Authorization": f"Bearer {tok_sr}", "X-School-Id": s_id}
    h_teacher = {"Authorization": f"Bearer {tok_t}", "X-School-Id": s_id}
    h_chef = {"Authorization": f"Bearer {tok_c}", "X-School-Id": s_id}

    # Admit a student + linked parent with Kenyan phone for support & WhatsApp broadcast tests
    grades = (await client.get("/api/v1/academics/grade-levels", headers=h_admin)).json()
    student = (
        await client.post(
            "/api/v1/students",
            headers=h_admin,
            json={
                "first_name": "Halima",
                "last_name": "Salim",
                "stream_id": grades[0]["streams"][0]["id"],
            },
        )
    ).json()
    await client.post(
        f"/api/v1/students/{student['id']}/guardians",
        headers=h_admin,
        json={
            "full_name": "Salim Bakari",
            "email": "salim.bakari@example.com",
            "phone": "0722987654",
            "password": "Password123!",
            "relationship_type": "father",
            "is_primary": True,
        },
    )
    tok_parent = await _login(client, "salim.bakari@example.com", "Password123!")
    h_parent = {"Authorization": f"Bearer {tok_parent}", "X-School-Id": s_id}

    # 2. Confidential Staff Complaint + FastAPI Evidence Upload
    cmp_resp = await client.post(
        "/api/v1/complaints",
        headers=h_teacher,
        json={
            "category": "workplace_conduct",
            "subject": "Irregular exam cupboard access",
            "incident_date": "2026-07-02",
            "details": "Observed unauthorized unlocking of exam store after 6 PM on Tuesday.",
            "people_involved": ["Store Clerk X"],
            "witnesses": ["Lab Technician Y", "Watchman Z"],
        },
    )
    assert cmp_resp.status_code == 201, cmp_resp.text
    cmp = cmp_resp.json()
    assert cmp["people_involved"] == ["Store Clerk X"]
    assert len(cmp["witnesses"]) == 2

    # Spoofed PDF rejected by magic-byte check (415)
    bad_upload = await client.post(
        f"/api/v1/complaints/{cmp['id']}/evidence",
        headers=h_teacher,
        files={"file": ("spoofed.pdf", b"NOT_A_REAL_PDF_FILE", "application/pdf")},
    )
    assert bad_upload.status_code == 415

    # Valid PDF evidence accepted (201)
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
    ev_resp = await client.post(
        f"/api/v1/complaints/{cmp['id']}/evidence",
        headers=h_teacher,
        files={"file": ("incident_photo_report.pdf", pdf_bytes, "application/pdf")},
    )
    assert ev_resp.status_code == 201, ev_resp.text
    ev = ev_resp.json()

    # STRICT CONFIDENTIALITY CHECKS:
    # School Admin, Senior Teacher, and other Staff (Chef) MUST NOT see the complaint or evidence!
    for other_h in (h_admin, h_sr, h_chef):
        assert (await client.get("/api/v1/complaints", headers=other_h)).json() == []
        assert (
            await client.get(f"/api/v1/complaints/{cmp['id']}", headers=other_h)
        ).status_code == 403
        assert (
            await client.get(f"/api/v1/complaints/{cmp['id']}/evidence/{ev['id']}", headers=other_h)
        ).status_code == 403
        assert (
            await client.patch(
                f"/api/v1/complaints/{cmp['id']}/review",
                headers=other_h,
                json={"status": "resolved"},
            )
        ).status_code == 403

    # Parents blocked completely from complaints (403)
    assert (await client.get("/api/v1/complaints", headers=h_parent)).status_code == 403

    # Submitting teacher can see own complaint & download evidence, but cannot review it
    own_list = (await client.get("/api/v1/complaints", headers=h_teacher)).json()
    assert len(own_list) == 1
    assert (
        await client.patch(
            f"/api/v1/complaints/{cmp['id']}/review",
            headers=h_teacher,
            json={"status": "resolved"},
        )
    ).status_code == 403

    # Headmaster (Principal) sees complaint, downloads exact evidence PDF, and resolves it!
    hm_list = (await client.get("/api/v1/complaints", headers=h_hm)).json()
    assert len(hm_list) == 1
    dl = await client.get(f"/api/v1/complaints/{cmp['id']}/evidence/{ev['id']}", headers=h_hm)
    assert dl.status_code == 200
    assert dl.content == pdf_bytes

    reviewed = await client.patch(
        f"/api/v1/complaints/{cmp['id']}/review",
        headers=h_hm,
        json={
            "status": "resolved",
            "headmaster_notes": "Store locks replaced and audit completed.",
        },
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["status"] == "resolved"

    # 3. Customer Support Tickets (Parent + Staff Leadership)
    tk = (
        await client.post(
            "/api/v1/support/tickets",
            headers=h_parent,
            json={
                "category": "transport",
                "priority": "high",
                "subject": "Morning bus stop timing inquiry",
                "description": "Could the Nyali bus arrive at 6:30 AM instead of 6:15 AM?",
            },
        )
    ).json()
    assert tk["status"] == "open"

    # Non-leadership staff (chef) cannot see parent's support ticket
    assert (await client.get("/api/v1/support/tickets", headers=h_chef)).json() == []

    # Senior teacher replies & resolves
    replied = await client.post(
        f"/api/v1/support/tickets/{tk['id']}/messages",
        headers=h_sr,
        json={"body": "We have coordinated with the transport officer to adjust the Nyali stop."},
    )
    assert replied.status_code == 200, replied.text
    assert replied.json()["status"] == "in_progress"
    assert len(replied.json()["messages"]) == 1

    resolved_tk = await client.patch(
        f"/api/v1/support/tickets/{tk['id']}/status",
        headers=h_sr,
        json={"status": "resolved"},
    )
    assert resolved_tk.status_code == 200
    assert resolved_tk.json()["status"] == "resolved"

    # 4. WhatsApp Notices Broadcaster
    bc_resp = await client.post(
        "/api/v1/communications/whatsapp/broadcasts",
        headers=h_hm,
        json={
            "title": "Term 1 Mid-Term Closing Dates",
            "category": "general",
            "audience": "all_parents",
            "message_body": "Learners break for mid-term on Thursday at 12:00 PM.",
        },
    )
    assert bc_resp.status_code == 201, bc_resp.text
    bc = bc_resp.json()
    assert bc["recipient_count"] == 1
    assert bc["delivered_count"] == 1

    wa_logs = (await client.get("/api/v1/notifications/whatsapp-logs", headers=h_hm)).json()
    assert any("254722987654" in log["recipient_phone"] for log in wa_logs)
