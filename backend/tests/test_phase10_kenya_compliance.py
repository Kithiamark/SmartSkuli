from datetime import date

from httpx import AsyncClient

from app.modules.auth.models import User


async def _login(client: AsyncClient, identifier: str, password: str) -> str:
    resp = await client.post(
        "/api/v1/auth/login", json={"identifier": identifier, "password": password}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


async def _hdr(client: AsyncClient, email: str, school_id: str) -> dict[str, str]:
    tok = await _login(client, email, "StrongUniquePassword!99")
    return {"Authorization": f"Bearer {tok}", "X-School-Id": school_id}


async def test_phase10_kenya_pathways_legacy_844_kemis_and_odpc(
    client: AsyncClient,
    platform_admin: User,
) -> None:
    """
    Verifies Phase 4 (Kenya Curriculum & Regulatory Compliance):
    1. 8-4-4 / KCSE explicitly marked Legacy (final cohort 2027).
    2. CBC Grades 10–12 use KICD Senior School pathways + per-learner elective selection
       (4 compulsory core + 3 chosen electives), while Grades 1–9 keep default-all + exemptions.
    3. KEMIS learner export (CSV & PDF) uses updated KEMIS headers & fields, with backward-compat
       /nemis alias preserved.
    4. ODPC Children's Data: Guardian consents, school retention policy, and immutable medical
       access audit logs on every read/write.
    """
    super_token = await _login(client, platform_admin.email, "SuperSecret123!")
    super_h = {"Authorization": f"Bearer {super_token}"}

    # --- 1. Legacy 8-4-4 check ---
    s844_id = (
        await client.post(
            "/api/v1/platform/schools",
            headers=super_h,
            json={
                "name": "Nyeri Legacy High",
                "slug": "nyeri-legacy-high",
                "curriculum_preset": "844",
                "initial_admin": {
                    "email": "admin@nyerilegacy.ac.ke",
                    "full_name": "Admin Nyeri",
                    "password": "StrongUniquePassword!99",
                },
            },
        )
    ).json()["school"]["id"]
    h_844 = await _hdr(client, "admin@nyerilegacy.ac.ke", s844_id)
    p844 = await client.get("/api/v1/academics/pathways", headers=h_844)
    assert p844.status_code == 200, p844.text
    assert p844.json()["is_legacy_844"] is True
    assert p844.json()["final_cohort_year"] == 2027
    assert "2027" in p844.json()["curriculum_label"]

    # --- 2. CBC School with Grades 10–12 Pathways + KEMIS + ODPC ---
    cbc_id = (
        await client.post(
            "/api/v1/platform/schools",
            headers=super_h,
            json={
                "name": "Nairobi Senior CBC School",
                "slug": "nairobi-senior-cbc",
                "curriculum_preset": "cbc",
                "initial_admin": {
                    "email": "admin@nairobisenior.ac.ke",
                    "full_name": "Admin Nairobi",
                    "password": "StrongUniquePassword!99",
                },
            },
        )
    ).json()["school"]["id"]
    h_admin = await _hdr(client, "admin@nairobisenior.ac.ke", cbc_id)

    # Add Secretary, Nurse, Teacher
    for email, name, role, dept in [
        ("sec@nairobisenior.ac.ke", "Secretary Anne", "non_teaching_staff", "administration"),
        ("nurse@nairobisenior.ac.ke", "Nurse Joyce", "non_teaching_staff", "clinic"),
        ("teach@nairobisenior.ac.ke", "Teacher Brian", "teacher", "academics"),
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

    h_sec = await _hdr(client, "sec@nairobisenior.ac.ke", cbc_id)
    h_nurse = await _hdr(client, "nurse@nairobisenior.ac.ke", cbc_id)
    h_teach = await _hdr(client, "teach@nairobisenior.ac.ke", cbc_id)

    # Verify KICD Pathways catalog has 4 cores + 3 pathways
    cat_resp = await client.get("/api/v1/academics/pathways", headers=h_admin)
    assert cat_resp.status_code == 200, cat_resp.text
    cat = cat_resp.json()
    assert cat["is_legacy_844"] is False
    assert {p["code"] for p in cat["pathways"]} == {"stem", "social_sciences", "arts_sports"}
    assert {s["code"] for s in cat["core_subjects"]} >= {"ENG", "KIS", "MATH", "CSL"}

    # Lookup Grade 7 (Junior) and Grade 10 (Senior) streams
    grades = (await client.get("/api/v1/academics/grade-levels", headers=h_admin)).json()
    g7_stream = next(g["streams"][0]["id"] for g in grades if g["code"] == "G7")
    g10_stream = next(g["streams"][0]["id"] for g in grades if g["code"] == "G10")

    # Enroll Junior learner (Grade 7) -> all_with_exemptions
    s_jr = await client.post(
        "/api/v1/students",
        headers=h_sec,
        json={
            "first_name": "Wanjiku",
            "last_name": "Mwangi",
            "gender": "female",
            "stream_id": g7_stream,
        },
    )
    assert s_jr.status_code == 201, s_jr.text
    assert s_jr.json()["subject_selection_mode"] == "all_with_exemptions"
    assert all(sub["is_taking"] for sub in s_jr.json()["subjects"])

    # Enroll Senior learner (Grade 10) with KEMIS fields -> pathway_electives
    s_sr = await client.post(
        "/api/v1/students",
        headers=h_sec,
        json={
            "first_name": "Kelvin",
            "last_name": "Odhiambo",
            "gender": "male",
            "date_of_birth": date(2010, 5, 14).isoformat(),
            "kemis_upi": "KEM-2026-0091",
            "county_of_birth": "Kisumu",
            "sub_county_of_birth": "Kisumu Central",
            "religion": "Christian",
            "stream_id": g10_stream,
        },
    )
    assert s_sr.status_code == 201, s_sr.text
    sr = s_sr.json()
    sr_id = sr["id"]
    assert sr["kemis_upi"] == "KEM-2026-0091"
    assert sr["subject_selection_mode"] == "pathway_electives"
    assert sr["senior_pathway"] is None
    # Before choosing electives, non-core subjects are NOT defaulted to taking!
    non_core_before = [sub for sub in sr["subjects"] if not sub["is_core"]]
    assert non_core_before and all(not sub["is_taking"] for sub in non_core_before)

    # Pick STEM pathway + 3 electives (BIO, CHEM, PHY)
    stem_track = next(p for p in cat["pathways"] if p["code"] == "stem")
    bio_chem_phy = [s["id"] for s in stem_track["subjects"] if s["code"] in {"BIO", "CHEM", "PHY"}]
    assert len(bio_chem_phy) == 3

    pw_resp = await client.put(
        f"/api/v1/students/{sr_id}/pathway",
        headers=h_teach,
        json={
            "pathway_code": "stem",
            "elective_subject_ids": bio_chem_phy,
            "notes": "Aspiring biomedical engineer",
        },
    )
    assert pw_resp.status_code == 200, pw_resp.text
    assert pw_resp.json()["pathway_code"] == "stem"
    assert pw_resp.json()["total_selected_subjects"] == 7

    # Re-read dossier: 7 subjects taking (4 cores + BIO/CHEM/PHY), others false
    sr_after = (await client.get(f"/api/v1/students/{sr_id}", headers=h_teach)).json()
    taking_codes = {sub["subject_code"] for sub in sr_after["subjects"] if sub["is_taking"]}
    assert taking_codes == {"ENG", "KIS", "MATH", "CSL", "BIO", "CHEM", "PHY"}

    # --- 3. KEMIS Export (Secretary + Reports Center + Legacy /nemis alias) ---
    kemis_csv = await client.get("/api/v1/students/exports/kemis?format=csv", headers=h_sec)
    assert kemis_csv.status_code == 200, kemis_csv.text
    assert "kemis-learners-" in kemis_csv.headers["content-disposition"]
    body = kemis_csv.text
    assert "KEMIS UPI" in body
    assert "Date of Birth (DD/MM/YYYY)" in body
    assert "14/05/2010" in body
    assert "Kisumu" in body
    assert "STEM" in body

    # Backward-compatible alias still works
    nemis_alias = await client.get("/api/v1/students/exports/nemis?format=csv", headers=h_sec)
    assert nemis_alias.status_code == 200

    # Reports Center KEMIS PDF export works
    rep_pdf = await client.get("/api/v1/reports/export/kemis?format=pdf", headers=h_admin)
    assert rep_pdf.status_code == 200
    assert rep_pdf.content.startswith(b"%PDF")

    # --- 4. ODPC Compliance: Guardian Consents, Retention Policy & Medical Access Logs ---
    # Link Guardian to Senior learner
    gl = await client.post(
        f"/api/v1/students/{sr_id}/guardians",
        headers=h_sec,
        json={
            "email": "parent.kelvin@example.com",
            "full_name": "Beatrice Odhiambo",
            "phone": "+254711998877",
            "password": "StrongUniquePassword!99",
            "relationship_type": "mother",
            "is_primary": True,
        },
    )
    assert gl.status_code == 201, gl.text
    h_guard = await _hdr(client, "parent.kelvin@example.com", cbc_id)

    # Guardian grants medical_care and withdraws photography_media
    c_grant = await client.put(
        f"/api/v1/students/{sr_id}/consents/medical_care",
        headers=h_guard,
        json={"granted": True, "notes": "Signed parent consent"},
    )
    assert c_grant.status_code == 200, c_grant.text
    assert c_grant.json()["granted"] is True
    assert c_grant.json()["consented_at"] is not None

    c_withdraw = await client.put(
        f"/api/v1/students/{sr_id}/consents/photography_media",
        headers=h_guard,
        json={"granted": False, "notes": "Do not publish photos publicly"},
    )
    assert c_withdraw.status_code == 200, c_withdraw.text
    assert c_withdraw.json()["granted"] is False
    assert c_withdraw.json()["withdrawn_at"] is not None

    # Teacher cannot alter guardian consents
    c_denied = await client.put(
        f"/api/v1/students/{sr_id}/consents/photography_media",
        headers=h_teach,
        json={"granted": True},
    )
    assert c_denied.status_code == 403

    # School Data Retention Policy
    ret_put = await client.put(
        "/api/v1/schools/compliance/retention",
        headers=h_admin,
        json={
            "academic_records_years": 12,
            "medical_records_years": 8,
            "discipline_records_years": 5,
            "finance_records_years": 7,
            "admissions_inquiries_years": 2,
            "inactive_guardian_years": 3,
            "dpo_name": "Grace Mutiso",
            "dpo_email": "dpo@nairobisenior.ac.ke",
            "odpc_registration_number": "ODPC-KE-2026-0412",
        },
    )
    assert ret_put.status_code == 200, ret_put.text
    assert ret_put.json()["odpc_registration_number"] == "ODPC-KE-2026-0412"
    ret_get = await client.get("/api/v1/schools/compliance/retention", headers=h_guard)
    assert ret_get.status_code == 200
    assert ret_get.json()["academic_records_years"] == 12

    # Immutable Medical Access Audit Logs: Nurse writes medical profile & reads immunizations
    med_up = await client.put(
        f"/api/v1/students/{sr_id}/medical",
        headers=h_nurse,
        json={"blood_group": "O+", "allergies": "Penicillin"},
    )
    assert med_up.status_code == 200, med_up.text
    imm_get = await client.get(f"/api/v1/students/{sr_id}/immunizations", headers=h_nurse)
    assert imm_get.status_code == 200

    # Secretary viewing dossier should have medical redacted (ODPC least-privilege)
    sec_dossier = (await client.get(f"/api/v1/students/{sr_id}", headers=h_sec)).json()
    assert sec_dossier["medical_profile"] is None

    # Guardian & Nurse can inspect the Medical Access Audit Log; Teacher gets 403
    logs_guard = await client.get(f"/api/v1/students/{sr_id}/medical/access-logs", headers=h_guard)
    assert logs_guard.status_code == 200, logs_guard.text
    actions = {entry["action"] for entry in logs_guard.json()}
    assert "update_medical_profile" in actions
    assert "view_immunizations" in actions

    logs_teach = await client.get(f"/api/v1/students/{sr_id}/medical/access-logs", headers=h_teach)
    assert logs_teach.status_code == 403
