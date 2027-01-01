# Module: Whole-School Food Budget & Catering + Games, Kits & Co-Curricular

> Covers **Upgrade Phase 5**: Whole-school food budget vs procurement spend tracking, food store Stock-In deliveries & kitchen issues, weekly meal timetables, KSSSA games & co-curricular calendars with NEMIS-linked student squads, and sports kit check-out & post-tournament return ledgers.

---

## 1. Whole-School Food Budget & Catering (`/api/v1/catering/*`)
- **Role & Department Scoping**:
  - `GET /catering/meal-timetable` is readable by **all Staff and Parents** so families can see the weekly dining schedule.
  - Budgets, Stock-In inventory, and Meal Timetable edits are scoped to `school_admin`, `principal`, `bursar`, and `non_teaching_staff` in the `catering` or `inventory` departments.
- **Automated Store & Budget Integrity**:
  - Logging a `stock_in` transaction (`POST /catering/transactions`) records supplier, delivery note/LPO ref, unit cost, and total cost; automatically recalculates the item's weighted `average_unit_cost`, increments `current_stock`, and adds `total_cost` to the linked `FoodBudget.spent_amount`.
  - Logging a `stock_out` (Kitchen Issue) or `wastage` entry guards against issuing more than available stock (`400`) and automatically flags `is_low_stock` whenever `current_stock <= reorder_level`.

## 2. Games, Sports Kits & Co-Curricular (`/api/v1/cocurricular/*`)
- **KSSSA-Aligned Events Calendar**:
  - Tracks sports fixtures, music/drama festivals, clubs, science congress, and scouting with Kenyan competition levels (`school`, `sub_county`, `county`, `regional`, `national`, `feasssa`).
  - Student squads (`cocurricular_participants`) expose `admission_number` and `nemis_upi` for KSSSA accreditation.
- **Sports Kit Check-Out & Post-Tournament Audit**:
  - `sports_kit_items` tracks coded assets (e.g. `FB-J01`) with `total_quantity`, `available_quantity`, and `issued_quantity`.
  - `POST /cocurricular/kit-issues` checks out kits to a student, coach, or squad and atomically decrements `available_quantity`.
  - `PATCH /cocurricular/kit-issues/{id}/return` supports **partial returns** (`partially_returned`) and records condition (`good`, `fair`, `damaged`, `lost` — automatically writing off lost items from `total_quantity`).

---

## 3. Database Schema & PostgreSQL RLS (`0014_catering_and_cocurricular.py`)
All 8 tables enforce `FORCE ROW LEVEL SECURITY`:
- `food_budgets`, `food_inventory_items`, `food_stock_transactions`, `meal_timetables`
- `cocurricular_events`, `cocurricular_participants`, `sports_kit_items`, `sports_kit_issues`

---

## 4. Key Files
- Backend Catering: [models.py](../../backend/app/modules/catering/models.py), [schemas.py](../../backend/app/modules/catering/schemas.py), [service.py](../../backend/app/modules/catering/service.py), [router.py](../../backend/app/modules/catering/router.py)
- Backend Co-Curricular: [models.py](../../backend/app/modules/cocurricular/models.py), [schemas.py](../../backend/app/modules/cocurricular/schemas.py), [service.py](../../backend/app/modules/cocurricular/service.py), [router.py](../../backend/app/modules/cocurricular/router.py)
- Migration & Tests: [0014_catering_and_cocurricular.py](../../backend/alembic/versions/0014_catering_and_cocurricular.py), [test_phase5_catering_and_cocurricular.py](../../backend/tests/test_phase5_catering_and_cocurricular.py)
- Frontend UI: [CateringPage.tsx](../../frontend/src/features/catering/CateringPage.tsx), [CocurricularPage.tsx](../../frontend/src/features/cocurricular/CocurricularPage.tsx)
