from httpx import AsyncClient

from app.modules.auth.models import User


async def _login(client: AsyncClient, identifier: str, password: str) -> str:
    resp = await client.post(
        "/api/v1/auth/login", json={"identifier": identifier, "password": password}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


async def test_phase4_bursar_unified_billing_mpesa_bank_visa_installments_and_transport_maps(
    client: AsyncClient,
    platform_admin: User,
) -> None:
    super_token = await _login(client, platform_admin.email, "SuperSecret123!")
    super_h = {"Authorization": f"Bearer {super_token}"}

    # 1. Onboard school & staff (Bursar, Transport Officer, Catering Officer, Teacher)
    s_id = (
        await client.post(
            "/api/v1/platform/schools",
            headers=super_h,
            json={
                "name": "Kilimani Premier Academy",
                "slug": "kilimani-premier",
                "curriculum_preset": "cbc",
                "initial_admin": {
                    "email": "admin@kilimani.ac.ke",
                    "full_name": "Admin Kilimani",
                    "password": "Password123!",
                },
            },
        )
    ).json()["school"]["id"]

    tok_admin = await _login(client, "admin@kilimani.ac.ke", "Password123!")
    h_admin = {"Authorization": f"Bearer {tok_admin}", "X-School-Id": s_id}

    for email, name, role, dept in [
        ("bursar@kilimani.ac.ke", "Bursar Jane", "bursar", "administration"),
        ("transport@kilimani.ac.ke", "David Fleet", "non_teaching_staff", "transport"),
        ("chef@kilimani.ac.ke", "Chef Omar", "non_teaching_staff", "catering"),
        ("teacher@kilimani.ac.ke", "Teacher Anne", "teacher", "academics"),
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

    h_bursar = {
        "Authorization": f"Bearer {await _login(client, 'bursar@kilimani.ac.ke', 'Password123!')}",
        "X-School-Id": s_id,
    }
    tok_tr = await _login(client, "transport@kilimani.ac.ke", "Password123!")
    h_transport = {"Authorization": f"Bearer {tok_tr}", "X-School-Id": s_id}
    h_chef = {
        "Authorization": f"Bearer {await _login(client, 'chef@kilimani.ac.ke', 'Password123!')}",
        "X-School-Id": s_id,
    }
    h_teacher = {
        "Authorization": f"Bearer {await _login(client, 'teacher@kilimani.ac.ke', 'Password123!')}",
        "X-School-Id": s_id,
    }

    # 2. Admit a Day student (with Guardian) and a Boarding student
    grades = (await client.get("/api/v1/academics/grade-levels", headers=h_admin)).json()
    years = (await client.get("/api/v1/academics/years", headers=h_admin)).json()
    term_id = years[0]["terms"][0]["id"]
    stream_id = grades[0]["streams"][0]["id"]

    st_day = (
        await client.post(
            "/api/v1/students",
            headers=h_admin,
            json={
                "first_name": "Amani",
                "last_name": "Njoroge",
                "gender": "female",
                "boarding_status": "day",
                "stream_id": stream_id,
            },
        )
    ).json()
    g_resp = await client.post(
        f"/api/v1/students/{st_day['id']}/guardians",
        headers=h_admin,
        json={
            "full_name": "Mary Njoroge",
            "email": "mary.njoroge@example.com",
            "phone": "0712345678",
            "password": "Password123!",
            "relationship_type": "mother",
            "is_primary": True,
        },
    )
    assert g_resp.status_code == 201, g_resp.text
    st_boarder = (
        await client.post(
            "/api/v1/students",
            headers=h_admin,
            json={
                "first_name": "Kevin",
                "last_name": "Otieno",
                "gender": "male",
                "boarding_status": "boarding",
                "stream_id": stream_id,
            },
        )
    ).json()

    tok_parent = await _login(client, "mary.njoroge@example.com", "Password123!")
    h_parent = {"Authorization": f"Bearer {tok_parent}", "X-School-Id": s_id}

    # 3. Transport Routes, Geo Drop-Off Stops & Department RBAC
    assert (
        await client.post(
            "/api/v1/transport/routes",
            headers=h_chef,
            json={"name": "Unauthorized Route", "code": "RT-X"},
        )
    ).status_code == 403

    route_resp = await client.post(
        "/api/v1/transport/routes",
        headers=h_transport,
        json={
            "name": "Karen & Lang'ata Route",
            "code": "RT-A",
            "zone_label": "Zone 1",
            "vehicle_reg": "KDL 402B",
            "driver_name": "Joseph Mwangi",
            "driver_phone": "+254722111222",
            "termly_fee_two_way": 12000,
            "termly_fee_one_way": 7500,
        },
    )
    assert route_resp.status_code == 201, route_resp.text
    route = route_resp.json()

    stop_resp = await client.post(
        f"/api/v1/transport/routes/{route['id']}/stops",
        headers=h_transport,
        json={
            "name": "Galleria Mall Stage",
            "landmark": "Main Entrance",
            "stop_order": 1,
            "latitude": -1.3426,
            "longitude": 36.7641,
            "pickup_time": "06:35",
            "dropoff_time": "16:40",
            "zone_fee_override": 15000,
        },
    )
    assert stop_resp.status_code == 201, stop_resp.text
    stop = stop_resp.json()

    assign_resp = await client.put(
        "/api/v1/transport/assignments",
        headers=h_transport,
        json={
            "student_id": st_day["id"],
            "route_id": route["id"],
            "stop_id": stop["id"],
            "trip_mode": "two_way",
        },
    )
    assert assign_resp.status_code == 200, assign_resp.text
    assert assign_resp.json()["agreed_termly_fee"] == 15000.0

    # Parent sees child's drop-off assignment & coordinates
    parent_transport = (await client.get("/api/v1/transport/assignments", headers=h_parent)).json()
    assert len(parent_transport) == 1
    assert parent_transport[0]["stop_name"] == "Galleria Mall Stage"

    # 4. Per-School Encrypted Payment Config (M-Pesa Paybill + Bank + Visa)
    assert (await client.get("/api/v1/finance/summary", headers=h_teacher)).status_code == 403

    cfg_resp = await client.put(
        "/api/v1/finance/payment-config",
        headers=h_bursar,
        json={
            "mpesa_enabled": True,
            "mpesa_mode": "sandbox_mock",
            "mpesa_channel_type": "paybill",
            "mpesa_shortcode": "522522",
            "mpesa_consumer_key": "secret-consumer-key",
            "mpesa_consumer_secret": "secret-consumer-secret",
            "mpesa_passkey": "secret-passkey",
            "bank_enabled": True,
            "bank_name": "KCB Bank",
            "bank_account_number": "1100223344",
            "visa_enabled": True,
            "visa_merchant_id": "MERCH-KE-01",
            "visa_api_key": "visa-live-secret",
        },
    )
    assert cfg_resp.status_code == 200, cfg_resp.text
    assert cfg_resp.json()["has_mpesa_credentials"] is True
    assert cfg_resp.json()["has_visa_credentials"] is True
    assert "secret-consumer-key" not in cfg_resp.text

    # 5. Fee Structures & Unified Term Billing (Tuition + Boarding/Day + Transport)
    fs_day = await client.post(
        "/api/v1/finance/fee-structures",
        headers=h_bursar,
        json={
            "term_id": term_id,
            "name": "Day Scholars Term 1",
            "boarding_status": "day",
            "items": [{"vote_head": "Tuition", "amount": 20000, "category": "tuition"}],
            "due_date": "2026-02-15",
        },
    )
    assert fs_day.status_code == 201, fs_day.text

    fs_board = await client.post(
        "/api/v1/finance/fee-structures",
        headers=h_bursar,
        json={
            "term_id": term_id,
            "name": "Boarders Term 1",
            "boarding_status": "boarding",
            "items": [
                {"vote_head": "Tuition", "amount": 20000, "category": "tuition"},
                {"vote_head": "Boarding & Meals", "amount": 18000, "category": "boarding"},
            ],
            "due_date": "2026-02-15",
        },
    )
    assert fs_board.status_code == 201, fs_board.text

    gen_resp = await client.post(
        "/api/v1/finance/invoices/generate-term",
        headers=h_bursar,
        json={"term_id": term_id, "include_transport": True},
    )
    assert gen_resp.status_code == 200, gen_resp.text
    gen = gen_resp.json()
    assert gen["invoices_created"] == 2
    assert gen["transport_included_count"] == 1
    assert gen["total_billed_amount"] == 73000.0  # 35,000 + 38,000

    # Idempotent re-generation creates 0 duplicates
    gen2 = (
        await client.post(
            "/api/v1/finance/invoices/generate-term",
            headers=h_bursar,
            json={"term_id": term_id, "include_transport": True},
        )
    ).json()
    assert gen2["invoices_created"] == 0
    assert gen2["skipped_existing"] == 2

    invoices = (
        await client.get(f"/api/v1/finance/invoices?term_id={term_id}", headers=h_bursar)
    ).json()
    inv_day = next(i for i in invoices if i["student_id"] == st_day["id"])
    inv_board = next(i for i in invoices if i["student_id"] == st_boarder["id"])
    assert inv_day["tuition_and_core_amount"] == 20000.0
    assert inv_day["transport_amount"] == 15000.0
    assert inv_day["total_billed"] == 35000.0
    assert inv_board["boarding_amount"] == 18000.0
    assert inv_board["total_billed"] == 38000.0

    # 6. Installments & Bursar Extended Payment Grace Deadline
    inst_resp = await client.post(
        f"/api/v1/finance/invoices/{inv_day['id']}/installments",
        headers=h_bursar,
        json={
            "installments": [
                {"label": "Installment 1", "amount_due": 20000, "due_date": "2026-01-20"},
                {"label": "Installment 2", "amount_due": 15000, "due_date": "2026-03-01"},
            ]
        },
    )
    assert inst_resp.status_code == 200, inst_resp.text
    assert len(inst_resp.json()["installments"]) == 2

    ext_resp = await client.patch(
        f"/api/v1/finance/invoices/{inv_day['id']}/extend",
        headers=h_bursar,
        json={
            "extended_due_date": "2099-04-30",
            "reason": "Parent requested end-of-month salary grace period",
            "notify_guardian": True,
        },
    )
    assert ext_resp.status_code == 200, ext_resp.text
    assert ext_resp.json()["status"] == "extended"

    # 7. Multi-Channel Payments (M-Pesa STK Push, Visa Card, Bank Transfer, M-Pesa C2B + Reconcile)
    stk_resp = await client.post(
        "/api/v1/finance/payments/mpesa-stk",
        headers=h_parent,
        json={
            "student_id": st_day["id"],
            "invoice_id": inv_day["id"],
            "phone": "0712345678",
            "amount": 10000,
            "auto_complete_mock": True,
        },
    )
    assert stk_resp.status_code == 201, stk_resp.text
    assert stk_resp.json()["status"] == "completed"

    visa_resp = await client.post(
        "/api/v1/finance/payments/visa",
        headers=h_parent,
        json={
            "student_id": st_day["id"],
            "invoice_id": inv_day["id"],
            "amount": 5000,
            "cardholder_name": "Mary Njoroge",
            "card_last4": "4242",
        },
    )
    assert visa_resp.status_code == 201, visa_resp.text
    assert visa_resp.json()["channel"] == "visa_card"

    bank_resp = await client.post(
        "/api/v1/finance/payments/manual",
        headers=h_bursar,
        json={
            "student_id": st_day["id"],
            "invoice_id": inv_day["id"],
            "channel": "bank_transfer",
            "amount": 5000,
            "external_reference": "KCB-88120",
            "bank_name": "KCB Bank",
        },
    )
    assert bank_resp.status_code == 201, bank_resp.text
    # Duplicate bank slip reference rejected
    assert (
        await client.post(
            "/api/v1/finance/payments/manual",
            headers=h_bursar,
            json={
                "student_id": st_day["id"],
                "invoice_id": inv_day["id"],
                "channel": "bank_transfer",
                "amount": 5000,
                "external_reference": "KCB-88120",
            },
        )
    ).status_code == 409

    # M-Pesa C2B Paybill Confirmation (Auto-Match + Idempotency check)
    c2b_payload = {
        "TransactionType": "Pay Bill",
        "TransID": "OEI221M6VM",
        "TransAmount": "5000.00",
        "BusinessShortCode": "522522",
        "BillRefNumber": st_day["admission_number"],
        "MSISDN": "254712345678",
        "FirstName": "Mary",
    }
    c2b_1 = (
        await client.post("/api/v1/finance/webhooks/mpesa/c2b", headers=h_bursar, json=c2b_payload)
    ).json()
    assert c2b_1["ResultCode"] == 0
    assert c2b_1["status"] == "completed"
    # Replay same TransID -> idempotent!
    c2b_dup = (
        await client.post("/api/v1/finance/webhooks/mpesa/c2b", headers=h_bursar, json=c2b_payload)
    ).json()
    assert "duplicate" in c2b_dup["ResultDesc"].lower()

    # Unmatched C2B deposit -> Bursar reconciles to clear final 10,000 balance
    unmatched = (
        await client.post(
            "/api/v1/finance/webhooks/mpesa/c2b",
            headers=h_bursar,
            json={
                "TransactionType": "Pay Bill",
                "TransID": "UNM998877",
                "TransAmount": "10000.00",
                "BusinessShortCode": "522522",
                "BillRefNumber": "TYPO-REF-99",
                "MSISDN": "254712345678",
                "FirstName": "Mary",
            },
        )
    ).json()
    assert unmatched["status"] == "unmatched"

    rec_resp = await client.post(
        f"/api/v1/finance/payments/{unmatched['payment_id']}/reconcile",
        headers=h_bursar,
        json={"student_id": st_day["id"], "invoice_id": inv_day["id"]},
    )
    assert rec_resp.status_code == 200, rec_resp.text
    assert rec_resp.json()["status"] == "completed"

    # 8. Statement & Guardian Privacy + Bursar Summary + WhatsApp Receipts
    stmt_resp = await client.get(
        f"/api/v1/finance/students/{st_day['id']}/statement", headers=h_parent
    )
    assert stmt_resp.status_code == 200, stmt_resp.text
    stmt = stmt_resp.json()
    assert stmt["total_billed"] == 35000.0
    assert stmt["total_paid"] == 35000.0
    assert stmt["total_balance"] == 0.0
    assert stmt["invoices"][0]["status"] == "paid"
    assert len(stmt["ledger"]) == 6  # 1 invoice debit + 5 payment credits

    # Guardian blocked from viewing another student's statement
    assert (
        await client.get(f"/api/v1/finance/students/{st_boarder['id']}/statement", headers=h_parent)
    ).status_code == 403

    summary = (
        await client.get(f"/api/v1/finance/summary?term_id={term_id}", headers=h_bursar)
    ).json()
    assert summary["total_billed"] == 73000.0
    assert summary["total_collected"] == 35000.0
    assert summary["total_arrears"] == 38000.0
    assert summary["unmatched_payments_count"] == 0
