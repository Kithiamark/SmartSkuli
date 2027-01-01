from decimal import Decimal

import pytest
from httpx import AsyncClient

from app.core.config import Settings, get_settings
from app.modules.auth.models import User
from app.modules.finance.adapters.mpesa import DarajaMpesaAdapter
from app.modules.finance.adapters.visa import VisaCardAdapter


async def _login(client: AsyncClient, identifier: str, password: str) -> str:
    resp = await client.post(
        "/api/v1/auth/login", json={"identifier": identifier, "password": password}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


async def test_phase8_bom_complaints_privilege_escalation_and_support_grants(
    client: AsyncClient,
    platform_admin: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    Verifies:
    1. Complaints about the Headmaster route exclusively to the BoM Chair (`bom_chair`).
       Headmaster CANNOT list, read, download evidence, or review BoM-directed complaints.
    2. Neither `school_admin` nor `platform_admin` can self-assign/self-promote to `principal`
       or `bom_chair` (or add a second principal once one exists) to read complaints.
    3. Platform admin school access requires a logged, time-limited Support Grant when enabled.
    """
    super_token = await _login(client, platform_admin.email, "SuperSecret123!")
    super_h = {"Authorization": f"Bearer {super_token}"}

    s_id = (
        await client.post(
            "/api/v1/platform/schools",
            headers=super_h,
            json={
                "name": "Kiambu Governance Academy",
                "slug": "kiambu-governance",
                "curriculum_preset": "cbc",
                "initial_admin": {
                    "email": "admin@kiambugov.ac.ke",
                    "full_name": "Admin Grace",
                    "password": "StrongUniquePassword!99",
                },
            },
        )
    ).json()["school"]["id"]

    tok_admin = await _login(client, "admin@kiambugov.ac.ke", "StrongUniquePassword!99")
    h_admin = {"Authorization": f"Bearer {tok_admin}", "X-School-Id": s_id}

    # Onboard initial Principal, BoM Chair, and a Teacher
    for email, name, role, dept in [
        ("principal@kiambugov.ac.ke", "Principal Kamau", "principal", "administration"),
        ("bom@kiambugov.ac.ke", "BoM Chair Mwangi", "bom_chair", "administration"),
        ("teacher@kiambugov.ac.ke", "Teacher Achieng", "teacher", "academics"),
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

    tok_hm = await _login(client, "principal@kiambugov.ac.ke", "StrongUniquePassword!99")
    tok_bom = await _login(client, "bom@kiambugov.ac.ke", "StrongUniquePassword!99")
    tok_t = await _login(client, "teacher@kiambugov.ac.ke", "StrongUniquePassword!99")
    h_hm = {"Authorization": f"Bearer {tok_hm}", "X-School-Id": s_id}
    h_bom = {"Authorization": f"Bearer {tok_bom}", "X-School-Id": s_id}
    h_teacher = {"Authorization": f"Bearer {tok_t}", "X-School-Id": s_id}
    h_super_school = {"Authorization": f"Bearer {super_token}", "X-School-Id": s_id}

    # 1. Teacher files a complaint ABOUT THE HEADMASTER -> routed to `bom_chair`
    bom_cmp_resp = await client.post(
        "/api/v1/complaints",
        headers=h_teacher,
        json={
            "recipient_role": "bom_chair",
            "category": "finance_integrity",
            "subject": "Procurement irregularity involving Headmaster",
            "details": "Direct single-source tender awarded without tender committee minutes.",
            "people_involved": ["Principal Kamau"],
            "witnesses": ["Deputy Principal"],
        },
    )
    assert bom_cmp_resp.status_code == 201, bom_cmp_resp.text
    bom_cmp = bom_cmp_resp.json()
    assert bom_cmp["recipient_role"] == "bom_chair"

    # Headmaster MUST NOT see, fetch, or review a BoM-directed complaint!
    assert (await client.get("/api/v1/complaints", headers=h_hm)).json() == []
    assert (
        await client.get(f"/api/v1/complaints/{bom_cmp['id']}", headers=h_hm)
    ).status_code == 403
    assert (
        await client.patch(
            f"/api/v1/complaints/{bom_cmp['id']}/review",
            headers=h_hm,
            json={"status": "dismissed"},
        )
    ).status_code == 403

    # BoM Chair sees and resolves the complaint about the Headmaster
    bom_list = (await client.get("/api/v1/complaints", headers=h_bom)).json()
    assert len(bom_list) == 1
    assert bom_list[0]["id"] == bom_cmp["id"]
    bom_review = await client.patch(
        f"/api/v1/complaints/{bom_cmp['id']}/review",
        headers=h_bom,
        json={"status": "under_review", "headmaster_notes": "BoM audit subcommittee convened."},
    )
    assert bom_review.status_code == 200, bom_review.text
    assert bom_review.json()["status"] == "under_review"

    # Teacher also files a normal complaint routed to Principal -> BoM Chair cannot read it
    hm_cmp = (
        await client.post(
            "/api/v1/complaints",
            headers=h_teacher,
            json={
                "recipient_role": "principal",
                "category": "workplace_conduct",
                "subject": "Lab safety issue",
                "details": "Chemistry store ventilation fan has been broken for two weeks.",
            },
        )
    ).json()
    assert (
        await client.get(f"/api/v1/complaints/{hm_cmp['id']}", headers=h_bom)
    ).status_code == 403
    assert len((await client.get("/api/v1/complaints", headers=h_hm)).json()) == 1

    # 2. PRIVILEGE ESCALATION TESTS:
    # 2a. School Admin CANNOT promote themselves to `principal` or `bom_chair`
    members = (await client.get("/api/v1/schools/members", headers=h_admin)).json()
    admin_mem = next(m for m in members if m["email"] == "admin@kiambugov.ac.ke")
    for target_role in ("principal", "bom_chair"):
        esc = await client.patch(
            f"/api/v1/schools/members/{admin_mem['membership_id']}",
            headers=h_admin,
            json={"role": target_role},
        )
        assert esc.status_code == 403, f"Admin self-promotion to {target_role} must be blocked"

    # 2b. School Admin CANNOT add a second `principal` or `bom_chair` sockpuppet once one exists
    sockpuppet = await client.post(
        "/api/v1/schools/members",
        headers=h_admin,
        json={
            "email": "fake.principal@kiambugov.ac.ke",
            "full_name": "Fake Principal",
            "password": "StrongUniquePassword!99",
            "role": "principal",
        },
    )
    assert sockpuppet.status_code == 403

    # 2c. Platform Admin CANNOT grant themselves `principal` or `bom_chair` and read complaints
    for target_role in ("principal", "bom_chair"):
        pa_esc = await client.post(
            "/api/v1/schools/members",
            headers=h_super_school,
            json={
                "email": platform_admin.email,
                "full_name": platform_admin.full_name,
                "password": "StrongUniquePassword!99",
                "role": target_role,
            },
        )
        assert pa_esc.status_code == 403, f"Platform admin self-grant of {target_role} must fail"

    assert (
        await client.get(f"/api/v1/complaints/{hm_cmp['id']}", headers=h_super_school)
    ).status_code == 403
    assert (
        await client.get(f"/api/v1/complaints/{bom_cmp['id']}", headers=h_super_school)
    ).status_code == 403

    # 3. LOGGED, TIME-LIMITED PLATFORM ADMIN SUPPORT ACCESS
    settings = get_settings()
    monkeypatch.setattr(settings, "require_platform_support_grant", True)

    # Blocked without an active support grant
    blocked = await client.get("/api/v1/schools/overview", headers=h_super_school)
    assert blocked.status_code == 403

    # Request a time-limited grant (logged in system_audit_logs)
    grant_resp = await client.post(
        "/api/v1/platform/support-access",
        headers=super_h,
        json={
            "school_id": s_id,
            "reason": "Investigating timetable sync ticket #402 per Principal request",
            "duration_minutes": 30,
        },
    )
    assert grant_resp.status_code == 201, grant_resp.text
    grant = grant_resp.json()
    assert grant["is_active"] is True

    # Allowed while grant is active
    allowed = await client.get("/api/v1/schools/overview", headers=h_super_school)
    assert allowed.status_code == 200

    # Even with an active support grant, Platform Admin STILL cannot read confidential complaints!
    assert (
        await client.get(f"/api/v1/complaints/{hm_cmp['id']}", headers=h_super_school)
    ).status_code == 403

    # Revoke grant -> blocked immediately again
    rev = await client.delete(f"/api/v1/platform/support-access/{grant['id']}", headers=super_h)
    assert rev.status_code == 204
    assert (await client.get("/api/v1/schools/overview", headers=h_super_school)).status_code == 403


async def test_phase8_finance_waiver_reversal_approval_and_catering_requisitions(
    client: AsyncClient,
    platform_admin: User,
) -> None:
    """
    Verifies:
    1. Bursar fee waivers & payment reversals require Principal approval before balances change.
    2. Cateress submits stock requests (cannot self-issue); Storekeeper fulfills/issues stock.
    """
    super_token = await _login(client, platform_admin.email, "SuperSecret123!")
    super_h = {"Authorization": f"Bearer {super_token}"}

    s_id = (
        await client.post(
            "/api/v1/platform/schools",
            headers=super_h,
            json={
                "name": "Nakuru Dual Control School",
                "slug": "nakuru-dual-control",
                "curriculum_preset": "cbc",
                "initial_admin": {
                    "email": "admin@nakurudual.ac.ke",
                    "full_name": "Admin Nakuru",
                    "password": "StrongUniquePassword!99",
                },
            },
        )
    ).json()["school"]["id"]

    tok_admin = await _login(client, "admin@nakurudual.ac.ke", "StrongUniquePassword!99")
    h_admin = {"Authorization": f"Bearer {tok_admin}", "X-School-Id": s_id}

    for email, name, role, dept in [
        ("principal@nakurudual.ac.ke", "Principal Kiprono", "principal", "administration"),
        ("bursar@nakurudual.ac.ke", "Bursar Jane", "bursar", "administration"),
        ("cateress@nakurudual.ac.ke", "Cateress Wanjiku", "non_teaching_staff", "catering"),
        ("store@nakurudual.ac.ke", "Storekeeper Musa", "non_teaching_staff", "inventory"),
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

    tok_hm = await _login(client, "principal@nakurudual.ac.ke", "StrongUniquePassword!99")
    tok_bursar = await _login(client, "bursar@nakurudual.ac.ke", "StrongUniquePassword!99")
    tok_cat = await _login(client, "cateress@nakurudual.ac.ke", "StrongUniquePassword!99")
    tok_store = await _login(client, "store@nakurudual.ac.ke", "StrongUniquePassword!99")
    h_hm = {"Authorization": f"Bearer {tok_hm}", "X-School-Id": s_id}
    h_bursar = {"Authorization": f"Bearer {tok_bursar}", "X-School-Id": s_id}
    h_cat = {"Authorization": f"Bearer {tok_cat}", "X-School-Id": s_id}
    h_store = {"Authorization": f"Bearer {tok_store}", "X-School-Id": s_id}

    # Setup learner + invoice + manual payment
    years = (await client.get("/api/v1/academics/years", headers=h_admin)).json()
    term_id = years[0]["terms"][0]["id"]
    grades = (await client.get("/api/v1/academics/grade-levels", headers=h_admin)).json()
    student = (
        await client.post(
            "/api/v1/students",
            headers=h_admin,
            json={
                "first_name": "Mercy",
                "last_name": "Chebet",
                "stream_id": grades[0]["streams"][0]["id"],
            },
        )
    ).json()

    await client.post(
        "/api/v1/finance/fee-structures",
        headers=h_bursar,
        json={
            "term_id": term_id,
            "name": "Term 1 Day Tuition",
            "boarding_status": "all",
            "items": [{"vote_head": "Tuition", "amount": 25000, "category": "tuition"}],
        },
    )
    await client.post(
        "/api/v1/finance/invoices/generate-term",
        headers=h_bursar,
        json={"term_id": term_id, "student_id": student["id"]},
    )
    inv = (await client.get("/api/v1/finance/invoices", headers=h_bursar)).json()[0]
    assert inv["balance"] == 25000.0

    pay = (
        await client.post(
            "/api/v1/finance/payments/manual",
            headers=h_bursar,
            json={
                "student_id": student["id"],
                "invoice_id": inv["id"],
                "channel": "bank_transfer",
                "amount": 10000,
                "external_reference": "KCB-998877",
            },
        )
    ).json()

    # 1. Bursar requests a KES 5,000 fee waiver
    waiver_req = (
        await client.post(
            "/api/v1/finance/adjustments",
            headers=h_bursar,
            json={
                "request_type": "waiver",
                "student_id": student["id"],
                "invoice_id": inv["id"],
                "amount": 5000,
                "reason": "County bursary scholarship approval letter #2026-88",
            },
        )
    ).json()
    assert waiver_req["status"] == "pending"

    # Balance MUST NOT change until Principal approves, and Bursar CANNOT self-approve!
    inv_before = (await client.get("/api/v1/finance/invoices", headers=h_bursar)).json()[0]
    assert inv_before["balance"] == 15000.0
    assert (
        await client.patch(
            f"/api/v1/finance/adjustments/{waiver_req['id']}/review",
            headers=h_bursar,
            json={"decision": "approved"},
        )
    ).status_code == 403

    # Principal approves waiver -> balance drops from 15,000 to 10,000
    w_approved = await client.patch(
        f"/api/v1/finance/adjustments/{waiver_req['id']}/review",
        headers=h_hm,
        json={"decision": "approved", "review_notes": "Verified bursary letter."},
    )
    assert w_approved.status_code == 200, w_approved.text
    inv_after_waiver = (await client.get("/api/v1/finance/invoices", headers=h_bursar)).json()[0]
    assert inv_after_waiver["balance"] == 10000.0
    assert inv_after_waiver["discount_amount"] == 5000.0

    # 2. Bursar requests payment reversal -> Principal approves -> balance increases back to 20,000
    rev_req = (
        await client.post(
            "/api/v1/finance/adjustments",
            headers=h_bursar,
            json={
                "request_type": "reversal",
                "student_id": student["id"],
                "payment_id": pay["id"],
                "amount": 10000,
                "reason": "Duplicate bank slip posted to wrong learner account",
            },
        )
    ).json()
    assert (
        await client.patch(
            f"/api/v1/finance/adjustments/{rev_req['id']}/review",
            headers=h_bursar,
            json={"decision": "approved"},
        )
    ).status_code == 403

    r_approved = await client.patch(
        f"/api/v1/finance/adjustments/{rev_req['id']}/review",
        headers=h_hm,
        json={"decision": "approved", "review_notes": "Confirmed bank slip duplicate."},
    )
    assert r_approved.status_code == 200, r_approved.text
    inv_after_rev = (await client.get("/api/v1/finance/invoices", headers=h_bursar)).json()[0]
    assert inv_after_rev["total_paid"] == 0.0
    assert inv_after_rev["balance"] == 20000.0

    # 3. Catering Stock Requisition Flow: Cateress requests -> Storekeeper issues
    item = (
        await client.post(
            "/api/v1/catering/inventory",
            headers=h_store,
            json={"name": "Beans (Rosecoco)", "category": "legumes_proteins", "unit": "kg"},
        )
    ).json()
    assert (
        await client.post(
            "/api/v1/catering/transactions",
            headers=h_store,
            json={
                "item_id": item["id"],
                "transaction_type": "stock_in",
                "quantity": 100,
                "unit_cost": 140,
            },
        )
    ).status_code == 201

    stock_req = (
        await client.post(
            "/api/v1/catering/stock-requests",
            headers=h_cat,
            json={"item_id": item["id"], "quantity_requested": 30, "purpose": "Thursday lunch"},
        )
    ).json()
    assert stock_req["status"] == "pending"

    # Cateress cannot self-issue her own stock request
    assert (
        await client.post(
            f"/api/v1/catering/stock-requests/{stock_req['id']}/fulfill",
            headers=h_cat,
            json={"decision": "issued"},
        )
    ).status_code == 403

    # Storekeeper fulfills -> stock drops from 100 to 70
    issued = await client.post(
        f"/api/v1/catering/stock-requests/{stock_req['id']}/fulfill",
        headers=h_store,
        json={"decision": "issued", "notes": "Weighed and handed over to kitchen"},
    )
    assert issued.status_code == 200, issued.text
    assert issued.json()["status"] == "issued"
    inv_items = (await client.get("/api/v1/catering/inventory", headers=h_store)).json()
    assert inv_items[0]["current_stock"] == 70.0


async def test_phase8_production_guards_block_mock_mpesa_and_seed_passwords(
    client: AsyncClient,
    platform_admin: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    Verifies:
    1. In production, missing M-Pesa/Visa keys raise RuntimeError (NEVER fall back to sandbox_mock).
    2. In production, validate_production_settings() fails fast on insecure defaults.
    3. In production, known seed passwords are blocked on login (403) and member creation (400).
    """
    # 1. Production settings fail-fast check
    prod_bad = Settings(environment="production")
    with pytest.raises(RuntimeError, match="Production security validation failed"):
        prod_bad.validate_production_settings()

    # 2. M-Pesa & Visa adapters MUST raise in production when keys are missing or mode=sandbox_mock
    settings = get_settings()
    monkeypatch.setattr(settings, "environment", "production")

    with pytest.raises(RuntimeError, match="Sandbox fallback is strictly disabled"):
        await DarajaMpesaAdapter().initiate_stk_push(
            config=None,
            phone="0712345678",
            amount=Decimal("5000"),
            account_reference="GA-001",
            transaction_desc="Fees",
        )

    with pytest.raises(RuntimeError, match="Sandbox fallback is strictly disabled"):
        await VisaCardAdapter().charge_card(
            config=None,
            amount=Decimal("5000"),
            card_last4="4242",
            cardholder_name="Grace Mwangi",
        )

    # 3. Seed passwords blocked on live systems:
    # Create a user in dev mode with a seed password, then verify login is blocked in prod.
    monkeypatch.setattr(settings, "environment", "development")
    super_token = await _login(client, platform_admin.email, "SuperSecret123!")
    super_h = {"Authorization": f"Bearer {super_token}"}
    s_id = (
        await client.post(
            "/api/v1/platform/schools",
            headers=super_h,
            json={
                "name": "Eldoret Prod Guard School",
                "slug": "eldoret-prod-guard",
                "curriculum_preset": "cbc",
                "initial_admin": {
                    "email": "seedpass@eldoret.ac.ke",
                    "full_name": "Demo Account",
                    "password": "DemoPass123!",
                },
            },
        )
    ).json()["school"]["id"]

    # Switch to production -> login with DemoPass123! MUST be blocked (403)
    monkeypatch.setattr(settings, "environment", "production")
    blocked_login = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "seedpass@eldoret.ac.ke", "password": "DemoPass123!"},
    )
    assert blocked_login.status_code == 403
    assert "blocked in production" in blocked_login.json()["detail"].lower()

    # Creating a new member with a seed password in production MUST be rejected (400).
    # First obtain a logged support grant (enforced in production for platform admins).
    grant_r = await client.post(
        "/api/v1/platform/support-access",
        headers=super_h,
        json={"school_id": s_id, "reason": "Prod password guard test", "duration_minutes": 15},
    )
    assert grant_r.status_code == 201, grant_r.text
    bad_member = await client.post(
        "/api/v1/schools/members",
        headers={"Authorization": f"Bearer {super_token}", "X-School-Id": s_id},
        json={
            "email": "newteacher@eldoret.ac.ke",
            "full_name": "Teacher Weak",
            "password": "Teacher123!",
            "role": "teacher",
        },
    )
    assert bad_member.status_code == 400
