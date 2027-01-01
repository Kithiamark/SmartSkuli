from httpx import AsyncClient

from app.modules.auth.models import User


async def _login(client: AsyncClient, identifier: str, password: str) -> str:
    resp = await client.post(
        "/api/v1/auth/login", json={"identifier": identifier, "password": password}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


async def test_phase5_food_budget_stock_meals_and_games_kits_cocurricular(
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
                "name": "Nyeri Highland School",
                "slug": "nyeri-highland",
                "curriculum_preset": "cbc",
                "initial_admin": {
                    "email": "admin@nyerihighland.ac.ke",
                    "full_name": "Admin Nyeri",
                    "password": "Password123!",
                },
            },
        )
    ).json()["school"]["id"]

    tok_admin = await _login(client, "admin@nyerihighland.ac.ke", "Password123!")
    h_admin = {"Authorization": f"Bearer {tok_admin}", "X-School-Id": s_id}

    for email, name, role, dept in [
        ("bursar@nyerihighland.ac.ke", "Bursar Ruth", "bursar", "administration"),
        ("chef@nyerihighland.ac.ke", "Chef Wambui", "non_teaching_staff", "catering"),
        ("store@nyerihighland.ac.ke", "Storekeeper Otieno", "non_teaching_staff", "inventory"),
        ("transport@nyerihighland.ac.ke", "Driver Karanja", "non_teaching_staff", "transport"),
        ("coach@nyerihighland.ac.ke", "Coach Kip", "teacher", "academics"),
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

    tok_bursar = await _login(client, "bursar@nyerihighland.ac.ke", "Password123!")
    tok_chef = await _login(client, "chef@nyerihighland.ac.ke", "Password123!")
    tok_store = await _login(client, "store@nyerihighland.ac.ke", "Password123!")
    tok_tr = await _login(client, "transport@nyerihighland.ac.ke", "Password123!")
    tok_coach = await _login(client, "coach@nyerihighland.ac.ke", "Password123!")
    h_bursar = {"Authorization": f"Bearer {tok_bursar}", "X-School-Id": s_id}
    h_chef = {"Authorization": f"Bearer {tok_chef}", "X-School-Id": s_id}
    h_store = {"Authorization": f"Bearer {tok_store}", "X-School-Id": s_id}
    h_transport = {"Authorization": f"Bearer {tok_tr}", "X-School-Id": s_id}
    h_coach = {"Authorization": f"Bearer {tok_coach}", "X-School-Id": s_id}

    # 2. Whole-School Food Budget, Stock-In Inventory & Meal Timetable
    years = (await client.get("/api/v1/academics/years", headers=h_admin)).json()
    term_id = years[0]["terms"][0]["id"]

    # Transport & regular teacher blocked from food budgets
    assert (await client.get("/api/v1/catering/budgets", headers=h_transport)).status_code == 403
    assert (await client.get("/api/v1/catering/budgets", headers=h_coach)).status_code == 403

    budget = (
        await client.post(
            "/api/v1/catering/budgets",
            headers=h_bursar,
            json={
                "term_id": term_id,
                "title": "Term 1 Whole-School Catering Budget",
                "allocated_amount": 500000,
            },
        )
    ).json()
    assert budget["allocated_amount"] == 500000.0

    item_resp = await client.post(
        "/api/v1/catering/inventory",
        headers=h_chef,
        json={
            "name": "Maize Flour (Unga)",
            "category": "grains_cereals",
            "unit": "kg",
            "reorder_level": 50,
        },
    )
    assert item_resp.status_code == 201, item_resp.text
    item = item_resp.json()

    # Separation of duties: Cateress CANNOT receive food deliveries (stock_in) -> 403
    chef_stock_in = await client.post(
        "/api/v1/catering/transactions",
        headers=h_chef,
        json={
            "item_id": item["id"],
            "budget_id": budget["id"],
            "transaction_type": "stock_in",
            "quantity": 200,
            "unit_cost": 110,
        },
    )
    assert chef_stock_in.status_code == 403

    # Storekeeper (inventory) receives food delivery linked to budget
    stock_in = await client.post(
        "/api/v1/catering/transactions",
        headers=h_store,
        json={
            "item_id": item["id"],
            "budget_id": budget["id"],
            "transaction_type": "stock_in",
            "quantity": 200,
            "unit_cost": 110,
            "supplier_name": "Unga Millers Ltd",
            "delivery_note_ref": "DN-4410",
        },
    )
    assert stock_in.status_code == 201, stock_in.text
    assert stock_in.json()["total_cost"] == 22000.0

    # Separation of duties: Storekeeper CANNOT directly log kitchen wastage/usage -> 403
    assert (
        await client.post(
            "/api/v1/catering/transactions",
            headers=h_store,
            json={"item_id": item["id"], "transaction_type": "stock_out", "quantity": 10},
        )
    ).status_code == 403

    budgets_after = (await client.get("/api/v1/catering/budgets", headers=h_bursar)).json()
    assert budgets_after[0]["spent_amount"] == 22000.0
    assert budgets_after[0]["remaining_amount"] == 478000.0

    # Kitchen Stock-Out triggers low stock warning (40 <= 50)
    stock_out = await client.post(
        "/api/v1/catering/transactions",
        headers=h_chef,
        json={
            "item_id": item["id"],
            "transaction_type": "stock_out",
            "quantity": 160,
        },
    )
    assert stock_out.status_code == 201, stock_out.text

    inv_after = (await client.get("/api/v1/catering/inventory", headers=h_chef)).json()
    assert inv_after[0]["current_stock"] == 40.0
    assert inv_after[0]["is_low_stock"] is True

    # Guard against over-issuing beyond available stock
    assert (
        await client.post(
            "/api/v1/catering/transactions",
            headers=h_chef,
            json={"item_id": item["id"], "transaction_type": "stock_out", "quantity": 100},
        )
    ).status_code == 400

    # Weekly Meal Timetable writable by catering, readable by all staff & parents
    meal_resp = await client.put(
        "/api/v1/catering/meal-timetable",
        headers=h_chef,
        json={
            "day_of_week": 1,
            "meal_slot": "lunch",
            "audience": "all",
            "menu_description": "Githeri with Sukuma Wiki & Banana",
            "serving_time": "13:00",
        },
    )
    assert meal_resp.status_code == 200, meal_resp.text
    meals_coach = (await client.get("/api/v1/catering/meal-timetable", headers=h_coach)).json()
    assert len(meals_coach) == 1
    assert "Githeri" in meals_coach[0]["menu_description"]

    # 3. Games, Sports Kits & Co-Curricular Activities
    grades = (await client.get("/api/v1/academics/grade-levels", headers=h_admin)).json()
    student = (
        await client.post(
            "/api/v1/students",
            headers=h_admin,
            json={
                "first_name": "Dennis",
                "last_name": "Mwangi",
                "gender": "male",
                "nemis_upi": "KE-UPI-778899",
                "stream_id": grades[0]["streams"][0]["id"],
            },
        )
    ).json()

    ev_resp = await client.post(
        "/api/v1/cocurricular/events",
        headers=h_coach,
        json={
            "title": "Sub-County KSSSA Football Finals",
            "category": "sports",
            "sport_or_club": "Football",
            "competition_level": "sub_county",
            "event_date": "2026-07-14",
            "venue": "Nyeri Stadium",
            "patron_or_coach": "Coach Kip",
        },
    )
    assert ev_resp.status_code == 201, ev_resp.text
    ev = ev_resp.json()

    part_resp = await client.post(
        f"/api/v1/cocurricular/events/{ev['id']}/participants",
        headers=h_coach,
        json={"student_id": student["id"], "role_or_position": "Captain"},
    )
    assert part_resp.status_code == 201, part_resp.text
    assert part_resp.json()["nemis_upi"] == "KE-UPI-778899"

    # Sports Kit Inventory, Check-Out & Post-Tournament Return Audit
    kit_resp = await client.post(
        "/api/v1/cocurricular/kits",
        headers=h_coach,
        json={
            "item_code": "FB-J01",
            "name": "Senior Football Jerseys (Orange)",
            "category": "jersey_uniform",
            "sport_name": "Football",
            "total_quantity": 22,
            "storage_location": "Games Store A",
        },
    )
    assert kit_resp.status_code == 201, kit_resp.text
    kit = kit_resp.json()

    issue_resp = await client.post(
        "/api/v1/cocurricular/kit-issues",
        headers=h_coach,
        json={
            "kit_item_id": kit["id"],
            "issued_to_label": "Senior Boys Football Squad",
            "quantity_issued": 15,
            "expected_return_date": "2026-07-16",
        },
    )
    assert issue_resp.status_code == 201, issue_resp.text
    issue = issue_resp.json()

    kits_mid = (await client.get("/api/v1/cocurricular/kits", headers=h_coach)).json()
    assert kits_mid[0]["available_quantity"] == 7
    assert kits_mid[0]["issued_quantity"] == 15

    # Partial return (14 good) + 1 lost
    ret_1 = await client.patch(
        f"/api/v1/cocurricular/kit-issues/{issue['id']}/return",
        headers=h_coach,
        json={"quantity_returned": 14, "return_condition": "good"},
    )
    assert ret_1.status_code == 200, ret_1.text
    assert ret_1.json()["status"] == "partially_returned"

    ret_2 = await client.patch(
        f"/api/v1/cocurricular/kit-issues/{issue['id']}/return",
        headers=h_coach,
        json={"quantity_returned": 1, "return_condition": "lost"},
    )
    assert ret_2.status_code == 200, ret_2.text
    assert ret_2.json()["status"] == "lost_damaged"

    kits_end = (await client.get("/api/v1/cocurricular/kits", headers=h_coach)).json()
    assert kits_end[0]["total_quantity"] == 21
    assert kits_end[0]["available_quantity"] == 21
