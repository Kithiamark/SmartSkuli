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


async def test_phase7_reports_center_csv_xlsx_pdf_public_site_templates_custom_routes_and_audit(
    client: AsyncClient,
    platform_admin: User,
) -> None:
    super_token = await _login(client, platform_admin.email, "SuperSecret123!")
    super_h = {"Authorization": f"Bearer {super_token}"}

    # 1. Onboard school & staff
    s_id = (
        await client.post(
            "/api/v1/platform/schools",
            headers=super_h,
            json={
                "name": "Kisumu Lakeside Junior School",
                "slug": "kisumu-lakeside",
                "curriculum_preset": "cbc",
                "initial_admin": {
                    "email": "admin@kisumulakeside.ac.ke",
                    "full_name": "Admin Kisumu",
                    "password": "Password123!",
                },
            },
        )
    ).json()["school"]["id"]

    tok_admin = await _login(client, "admin@kisumulakeside.ac.ke", "Password123!")
    h_admin = {"Authorization": f"Bearer {tok_admin}", "X-School-Id": s_id}

    await client.post(
        "/api/v1/schools/members",
        headers=h_admin,
        json={
            "email": "bursar@kisumulakeside.ac.ke",
            "full_name": "Bursar Achieng",
            "password": "Password123!",
            "role": "bursar",
        },
    )
    tok_bursar = await _login(client, "bursar@kisumulakeside.ac.ke", "Password123!")
    h_bursar = {"Authorization": f"Bearer {tok_bursar}", "X-School-Id": s_id}

    # Add 1 learner and 1 upcoming event for live public website & reports
    grades = (await client.get("/api/v1/academics/grade-levels", headers=h_admin)).json()
    await client.post(
        "/api/v1/students",
        headers=h_admin,
        json={
            "first_name": "Sharon",
            "last_name": "Atieno",
            "gender": "female",
            "nemis_upi": "KE-UPI-332211",
            "stream_id": grades[0]["streams"][0]["id"],
        },
    )
    await client.post(
        "/api/v1/cocurricular/events",
        headers=h_admin,
        json={
            "title": "Nyanza Regional Music Festival",
            "category": "music_drama",
            "competition_level": "regional",
            "event_date": "2026-08-12",
            "venue": "Kisumu Girls Hall",
        },
    )

    # 2. Centralized Reports & Compliance Exports (CSV, Excel & PDF)
    for domain in ("nemis", "attendance", "finance", "catering", "staff", "discipline", "knec"):
        for fmt in ("csv", "xlsx", "pdf"):
            r = await client.get(f"/api/v1/reports/export/{domain}?format={fmt}", headers=h_admin)
            assert r.status_code == 200, f"{domain}/{fmt}: {r.text}"
            if fmt == "pdf":
                assert r.content.startswith(b"%PDF-")
            elif fmt == "xlsx":
                wb = load_workbook(io.BytesIO(r.content))
                assert len(wb.sheetnames) >= 1

    # Bursar allowed finance & catering reports, blocked from discipline & nemis (403)
    assert (
        await client.get("/api/v1/reports/export/finance?format=pdf", headers=h_bursar)
    ).status_code == 200
    assert (
        await client.get("/api/v1/reports/export/discipline?format=csv", headers=h_bursar)
    ).status_code == 403

    # 3. School Marketing Front Page Template Selector & Custom Route Collision Guard
    # Reserved route slug '/dashboard' MUST be rejected (422)
    bad_route = await client.put(
        "/api/v1/site-settings",
        headers=h_admin,
        json={
            "template_key": "classic_academy",
            "custom_routes": [
                {
                    "slug": "dashboard",
                    "title": "Colliding Route",
                    "nav_label": "Bad",
                }
            ],
        },
    )
    assert bad_route.status_code == 422

    # Valid template switch + custom routes succeed
    save_site = await client.put(
        "/api/v1/site-settings",
        headers=h_admin,
        json={
            "template_key": "cbc_vibrant",
            "is_published": True,
            "tagline": "Nurturing Lake Region Innovators",
            "hero_headline": "Kisumu Lakeside Junior School",
            "contact_phone": "+254700112233",
            "custom_routes": [
                {
                    "slug": "admissions",
                    "title": "Join Our CBC Campus",
                    "nav_label": "Admissions",
                    "body_markdown": "Rolling admissions open for Term 1.",
                    "show_inquiry_form": True,
                },
                {
                    "slug": "events",
                    "title": "Festivals & Games",
                    "nav_label": "Events",
                    "show_live_events": True,
                },
                {
                    "slug": "boarding-life",
                    "title": "Boarding Life",
                    "nav_label": "Boarding",
                    "body_markdown": "Safe modern dormitories and balanced nutrition.",
                },
            ],
        },
    )
    assert save_site.status_code == 200, save_site.text
    assert save_site.json()["template_key"] == "cbc_vibrant"

    # Unauthenticated public visitor fetches live site with grades, subjects & upcoming events
    pub_resp = await client.get("/api/v1/public/kisumu-lakeside")
    assert pub_resp.status_code == 200, pub_resp.text
    pub = pub_resp.json()
    assert pub["template_key"] == "cbc_vibrant"
    assert len(pub["grade_levels"]) > 0
    assert len(pub["subjects"]) > 0
    assert any(ev["title"] == "Nyanza Regional Music Festival" for ev in pub["upcoming_events"])
    assert any(rt["slug"] == "boarding-life" for rt in pub["custom_routes"])

    # Unauthenticated parent submits Admissions Inquiry
    inq_resp = await client.post(
        "/api/v1/public/kisumu-lakeside/inquiries",
        json={
            "parent_name": "George Odhiambo",
            "parent_phone": "0711334455",
            "learner_name": "Victor Odhiambo",
            "target_grade": "Grade 7",
            "boarding_preference": "boarding",
            "message": "Please share the Term 1 boarding checklist.",
        },
    )
    assert inq_resp.status_code == 201, inq_resp.text
    inq_id = inq_resp.json()["id"]

    # Admin sees incoming inquiry & system audit logs (from exports + site update)
    inquiries = (await client.get("/api/v1/site-settings/inquiries", headers=h_admin)).json()
    assert len(inquiries) == 1
    upd_inq = await client.patch(
        f"/api/v1/site-settings/inquiries/{inq_id}",
        headers=h_admin,
        json={"status": "contacted"},
    )
    assert upd_inq.status_code == 200
    assert upd_inq.json()["status"] == "contacted"

    audit_logs = (await client.get("/api/v1/site-settings/audit-logs", headers=h_admin)).json()
    actions = {log["action"] for log in audit_logs}
    assert "export.finance" in actions
    assert "site.update_settings" in actions
