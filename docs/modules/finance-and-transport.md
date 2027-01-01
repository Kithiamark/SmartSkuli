# Module: Bursar Unified Finance (M-Pesa Paybill/Till, Bank & Visa) & Transport Drop-Off Maps

> Covers **Upgrade Phase 4**: Per-school encrypted M-Pesa Daraja (Paybill & Buy Goods Till), Bank Transfer, and Visa Card payment adapters; unified termly billing consolidating Tuition, Boarding/Day, and Transport route fees; Installment Plans & Bursar Extended Payment Periods; and interactive OpenStreetMap/Leaflet Transport Drop-Off Maps.

---

## 1. Architecture & Kenyan School Finance Standards
- **Unified Termly Billing**:
  - Schools define itemized Kenyan vote-head **Fee Structures** (`tuition`, `boarding`, `exam`, `activity`, `other`) per Term, optional Grade Level, and `boarding_status` (`all`, `day`, `boarding`).
  - Clicking **Generate Term Invoices** (`POST /api/v1/finance/invoices/generate-term`) matches each active learner to their most specific fee structure, automatically pulls their active `StudentTransportAssignment.agreed_termly_fee`, and creates an idempotent `StudentFeeInvoice` + `FeeLedgerEntry` (`debit_invoice`).
- **Modular Payment Adapters (`backend/app/modules/finance/adapters/`)**:
  - **`DarajaMpesaAdapter`** ([mpesa.py](../../backend/app/modules/finance/adapters/mpesa.py)): Supports both **Paybill** (`CustomerPayBillOnline`) and **Buy Goods Till** (`CustomerBuyGoodsOnline`) STK Push plus Safaricom **C2B Confirmation** parsing (`TransID`, `TransAmount`, `BillRefNumber`, `MSISDN`). Defaults to `sandbox_mock` locally for zero-config testing; per-school live credentials are encrypted at rest with Fernet (`app.core.encryption`).
  - **`VisaCardAdapter`** ([visa.py](../../backend/app/modules/finance/adapters/visa.py)): Authorizes card fee payments with local `sandbox_mock` fallback and configurable `VISA_GATEWAY_URL`.
  - **`BankTransferReconciler`** ([bank.py](../../backend/app/modules/finance/adapters/bank.py)): Normalizes and deduplicates bank deposit slips / EFT / RTGS references.
- **Idempotency & Unmatched Reconciliation**:
  - `fee_payments` enforces `UNIQUE(school_id, external_reference)` so duplicate Safaricom callbacks or double-entered bank slips never double-credit a learner.
  - Inbound M-Pesa C2B callbacks automatically match `BillRefNumber` to `students.admission_number`. Unrecognized references are saved as `status = 'unmatched'` for 1-click Bursar reconciliation (`POST /api/v1/finance/payments/{id}/reconcile`).
- **Installments, Extensions & WhatsApp Notices**:
  - Bursars can attach multi-milestone installment schedules (`POST /finance/invoices/{id}/installments`) and approve custom grace deadlines (`PATCH /finance/invoices/{id}/extend`). Every completed payment and approved extension dispatches both an **In-App** and **WhatsApp** notice to linked guardians.

---

## 2. Database Schema & PostgreSQL RLS (`0013_finance_and_transport.py`)
All 9 tables carry `school_id NOT NULL` and enforce `FORCE ROW LEVEL SECURITY`:

| Table | Purpose |
| :--- | :--- |
| `transport_routes` | Bus routes, zone labels, vehicle reg, driver contacts, 2-way & 1-way termly fees, map line color. |
| `transport_stops` | Geo-located pick-up/drop-off points (`latitude`, `longitude`, times, optional `zone_fee_override`). |
| `student_transport_assignments` | Per-year learner route/stop assignment & `agreed_termly_fee` feeding Bursar billing. |
| `school_payment_configs` | Per-school encrypted Daraja Paybill/Till, Bank Transfer, and Visa merchant configuration. |
| `fee_structures` | Itemized vote-head fee schedules per term, grade, and boarding/day status. |
| `student_fee_invoices` | Unified termly invoices (`tuition`, `boarding`, `transport`, `balance`, `extended_due_date`). |
| `fee_installment_plans` | Scheduled installment milestones auto-matched against payments in due-date order. |
| `fee_payments` | Multi-channel receipts (`mpesa_paybill`, `mpesa_till`, `bank_transfer`, `visa_card`, `cash`, `cheque`). |
| `fee_ledger_entries` | Immutable debit/credit running balance ledger per learner. |

---

## 3. API Reference

### Finance (`/api/v1/finance/*`)
- `GET /finance/summary?term_id=` — Real-time billed, collected, arrears, collection rate %, channel totals, and unmatched count (`bursar`, `principal`, `school_admin`).
- `GET/PUT /finance/payment-config` — Read masked instructions (Bursar/Guardian) or update encrypted M-Pesa/Bank/Visa settings (Bursar/Admin).
- `GET/POST/DELETE /finance/fee-structures` — Manage vote-head fee structures.
- `POST /finance/invoices/generate-term` — Idempotent unified term billing (Tuition + Boarding + Transport).
- `GET /finance/invoices` — List invoices & balances (strictly guardian-scoped for parents).
- `POST /finance/invoices/{id}/installments` — Define installment milestones.
- `PATCH /finance/invoices/{id}/extend` — Approve extended payment grace period + parent WhatsApp alert.
- `POST /finance/payments/manual`, `POST /finance/payments/mpesa-stk`, `POST /finance/payments/visa` — Record/initiate multi-channel fee payments.
- `POST /finance/webhooks/mpesa/c2b` & `POST /finance/payments/{id}/reconcile` — Idempotent C2B callback & unmatched deposit reconciliation.
- `GET /finance/students/{student_id}/statement` — Full printable learner fee statement & running ledger (guardian-scoped).

### Transport & Drop-Off Maps (`/api/v1/transport/*`)
- `GET /transport/routes` — All school bus routes & geo-located stops (Staff & Guardians).
- `POST/PATCH /transport/routes`, `POST /transport/routes/{id}/stops`, `DELETE /transport/stops/{id}` — Manage routes and map stops (`school_admin`, `principal`, `bursar`, or `non_teaching_staff` in `transport` department).
- `GET/PUT/DELETE /transport/assignments` — Bus manifest & student stop assignments (parents see only linked children).

---

## 4. Key Files
- Backend Finance: [models.py](../../backend/app/modules/finance/models.py), [schemas.py](../../backend/app/modules/finance/schemas.py), [service.py](../../backend/app/modules/finance/service.py), [router.py](../../backend/app/modules/finance/router.py), [mpesa.py](../../backend/app/modules/finance/adapters/mpesa.py), [visa.py](../../backend/app/modules/finance/adapters/visa.py), [bank.py](../../backend/app/modules/finance/adapters/bank.py)
- Backend Transport: [models.py](../../backend/app/modules/transport/models.py), [schemas.py](../../backend/app/modules/transport/schemas.py), [service.py](../../backend/app/modules/transport/service.py), [router.py](../../backend/app/modules/transport/router.py)
- Migration & Tests: [0013_finance_and_transport.py](../../backend/alembic/versions/0013_finance_and_transport.py), [test_phase4_finance_mpesa_and_transport.py](../../backend/tests/test_phase4_finance_mpesa_and_transport.py)
- Frontend UI: [FinancePage.tsx](../../frontend/src/features/finance/FinancePage.tsx), [TransportPage.tsx](../../frontend/src/features/transport/TransportPage.tsx), [DropOffMap.tsx](../../frontend/src/features/transport/DropOffMap.tsx)
