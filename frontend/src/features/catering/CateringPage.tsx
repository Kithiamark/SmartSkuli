import {
  AlertTriangle,
  ArrowDownToLine,
  ArrowUpFromLine,
  CheckCircle2,
  Package,
  Plus,
  UtensilsCrossed,
  Wallet,
  X,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'

import { useAuth } from '../../app/AuthContext'
import { apiRequest } from '../../lib/api'
import type {
  AcademicYearOut,
  FoodBudgetOut,
  FoodCategory,
  FoodInventoryItemOut,
  FoodStockRequestOut,
  FoodStockTransactionOut,
  MealSlot,
  MealTimetableOut,
  StockTransactionType,
} from '../../lib/types'

type TabKey = 'budgets' | 'inventory' | 'meals'

const DAYS = [
  { num: 1, label: 'Monday' },
  { num: 2, label: 'Tuesday' },
  { num: 3, label: 'Wednesday' },
  { num: 4, label: 'Thursday' },
  { num: 5, label: 'Friday' },
  { num: 6, label: 'Saturday' },
  { num: 7, label: 'Sunday' },
]

const MEAL_SLOTS: Array<{ key: MealSlot; label: string }> = [
  { key: 'breakfast', label: 'Breakfast' },
  { key: 'mid_morning', label: '10 AM Break' },
  { key: 'lunch', label: 'Lunch' },
  { key: 'supper', label: 'Supper' },
]

export function CateringPage() {
  const { user, activeMembership, activeSchoolId } = useAuth()
  const canManageCatering =
    Boolean(user?.is_platform_admin) ||
    activeMembership?.role === 'school_admin' ||
    activeMembership?.role === 'principal' ||
    activeMembership?.role === 'bursar' ||
    (activeMembership?.role === 'non_teaching_staff' &&
      (activeMembership?.department === 'catering' ||
        activeMembership?.department === 'inventory'))

  // Strict separation of duties: Storekeeper receives deliveries; Cateress requests & records usage
  const canReceiveStock =
    Boolean(user?.is_platform_admin) ||
    activeMembership?.role === 'school_admin' ||
    activeMembership?.role === 'principal' ||
    activeMembership?.role === 'bursar' ||
    (activeMembership?.role === 'non_teaching_staff' &&
      activeMembership?.department === 'inventory')
  const canRecordUsage =
    Boolean(user?.is_platform_admin) ||
    activeMembership?.role === 'school_admin' ||
    activeMembership?.role === 'principal' ||
    (activeMembership?.role === 'non_teaching_staff' &&
      activeMembership?.department === 'catering')

  const [tab, setTab] = useState<TabKey>(canManageCatering ? 'budgets' : 'meals')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const [years, setYears] = useState<AcademicYearOut[]>([])
  const [budgets, setBudgets] = useState<FoodBudgetOut[]>([])
  const [items, setItems] = useState<FoodInventoryItemOut[]>([])
  const [transactions, setTransactions] = useState<FoodStockTransactionOut[]>([])
  const [stockRequests, setStockRequests] = useState<FoodStockRequestOut[]>([])
  const [meals, setMeals] = useState<MealTimetableOut[]>([])

  // Stock Requisition Form (Cateress -> Storekeeper)
  const [showReqForm, setShowReqForm] = useState(false)
  const [reqItemId, setReqItemId] = useState('')
  const [reqQty, setReqQty] = useState('25')
  const [reqPurpose, setReqPurpose] = useState('')
  const [savingReq, setSavingReq] = useState(false)

  // Budget Form
  const [showBudgetForm, setShowBudgetForm] = useState(false)
  const [bTitle, setBTitle] = useState('')
  const [bTermId, setBTermId] = useState('')
  const [bAllocated, setBAllocated] = useState('450000')
  const [bNotes, setBNotes] = useState('')
  const [savingBudget, setSavingBudget] = useState(false)

  // New Inventory Item Form
  const [showItemForm, setShowItemForm] = useState(false)
  const [itemName, setItemName] = useState('')
  const [itemCategory, setItemCategory] = useState<FoodCategory>('grains_cereals')
  const [itemUnit, setItemUnit] = useState('kg')
  const [itemReorder, setItemReorder] = useState('50')

  // Stock-In / Stock-Out Form
  const [showTxForm, setShowTxForm] = useState(false)
  const [txItemId, setTxItemId] = useState('')
  const [txType, setTxType] = useState<StockTransactionType>(
    canReceiveStock ? 'stock_in' : 'stock_out',
  )
  const [txBudgetId, setTxBudgetId] = useState('')
  const [txQty, setTxQty] = useState('100')
  const [txUnitCost, setTxUnitCost] = useState('110')
  const [txSupplier, setTxSupplier] = useState('')
  const [txRef, setTxRef] = useState('')
  const [savingTx, setSavingTx] = useState(false)

  // Meal Slot Editor
  const [showMealForm, setShowMealForm] = useState(false)
  const [mealDay, setMealDay] = useState(1)
  const [mealSlot, setMealSlot] = useState<MealSlot>('lunch')
  const [mealAudience, setMealAudience] = useState<'all' | 'boarding' | 'day'>('all')
  const [mealMenu, setMealMenu] = useState('')
  const [mealTime, setMealTime] = useState('13:00')
  const [savingMeal, setSavingMeal] = useState(false)

  const allTerms = useMemo(
    () => years.flatMap((y) => y.terms.map((t) => ({ ...t, year_name: y.name }))),
    [years],
  )

  const loadAll = useCallback(async () => {
    if (!activeSchoolId) return
    setLoading(true)
    setError(null)
    try {
      const mealData = await apiRequest<MealTimetableOut[]>('/api/v1/catering/meal-timetable', {
        requireSchool: true,
      })
      setMeals(mealData)

      if (canManageCatering) {
        const [yearData, budgetData, itemData, txData, reqData] = await Promise.all([
          apiRequest<AcademicYearOut[]>('/api/v1/academics/years', { requireSchool: true }).catch(
            () => [],
          ),
          apiRequest<FoodBudgetOut[]>('/api/v1/catering/budgets', { requireSchool: true }),
          apiRequest<FoodInventoryItemOut[]>('/api/v1/catering/inventory', { requireSchool: true }),
          apiRequest<FoodStockTransactionOut[]>('/api/v1/catering/transactions', {
            requireSchool: true,
          }),
          apiRequest<FoodStockRequestOut[]>('/api/v1/catering/stock-requests', {
            requireSchool: true,
          }).catch(() => []),
        ])
        setYears(yearData)
        setBudgets(budgetData)
        setItems(itemData)
        setTransactions(txData)
        setStockRequests(reqData)
        if (budgetData[0]) setTxBudgetId((prev) => prev || budgetData[0].id)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load catering records')
    } finally {
      setLoading(false)
    }
  }, [activeSchoolId, canManageCatering])

  useEffect(() => {
    void loadAll()
  }, [loadAll])

  async function handleCreateStockRequest(e: React.FormEvent) {
    e.preventDefault()
    if (!reqItemId) return
    setSavingReq(true)
    setError(null)
    try {
      await apiRequest('/api/v1/catering/stock-requests', {
        method: 'POST',
        requireSchool: true,
        body: {
          item_id: reqItemId,
          quantity_requested: Number(reqQty),
          purpose: reqPurpose.trim(),
        },
      })
      setShowReqForm(false)
      setReqPurpose('')
      setNotice('Stock requisition submitted to the Storekeeper.')
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to submit stock request')
    } finally {
      setSavingReq(false)
    }
  }

  async function handleFulfillStockRequest(requestId: string, decision: 'issued' | 'rejected') {
    setError(null)
    try {
      await apiRequest(`/api/v1/catering/stock-requests/${requestId}/fulfill`, {
        method: 'POST',
        requireSchool: true,
        body: { decision },
      })
      setNotice(`Stock requisition ${decision}.`)
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to process stock requisition')
    }
  }

  async function handleCreateBudget(e: React.FormEvent) {
    e.preventDefault()
    setSavingBudget(true)
    setError(null)
    try {
      await apiRequest('/api/v1/catering/budgets', {
        method: 'POST',
        requireSchool: true,
        body: {
          title: bTitle.trim(),
          term_id: bTermId || null,
          allocated_amount: Number(bAllocated),
          notes: bNotes.trim() || null,
        },
      })
      setShowBudgetForm(false)
      setBTitle('')
      setBNotes('')
      setNotice('Whole-school food budget created.')
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create food budget')
    } finally {
      setSavingBudget(false)
    }
  }

  async function handleCreateItem(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    try {
      await apiRequest('/api/v1/catering/inventory', {
        method: 'POST',
        requireSchool: true,
        body: {
          name: itemName.trim(),
          category: itemCategory,
          unit: itemUnit.trim(),
          reorder_level: Number(itemReorder),
        },
      })
      setShowItemForm(false)
      setItemName('')
      setNotice('Food item added to store inventory.')
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create food item')
    }
  }

  async function handleRecordTransaction(e: React.FormEvent) {
    e.preventDefault()
    if (!txItemId) return
    setSavingTx(true)
    setError(null)
    try {
      await apiRequest('/api/v1/catering/transactions', {
        method: 'POST',
        requireSchool: true,
        body: {
          item_id: txItemId,
          budget_id: txType === 'stock_in' && txBudgetId ? txBudgetId : null,
          transaction_type: txType,
          quantity: Number(txQty),
          unit_cost: txType === 'stock_in' ? Number(txUnitCost) : 0,
          supplier_name: txSupplier.trim() || null,
          delivery_note_ref: txRef.trim() || null,
        },
      })
      setShowTxForm(false)
      setTxSupplier('')
      setTxRef('')
      setNotice(
        txType === 'stock_in'
          ? 'Food delivery Stock-In logged — store stock & budget spend updated.'
          : 'Kitchen Stock-Out recorded — remaining stock updated.',
      )
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to record stock movement')
    } finally {
      setSavingTx(false)
    }
  }

  async function handleSaveMeal(e: React.FormEvent) {
    e.preventDefault()
    setSavingMeal(true)
    setError(null)
    try {
      await apiRequest('/api/v1/catering/meal-timetable', {
        method: 'PUT',
        requireSchool: true,
        body: {
          day_of_week: mealDay,
          meal_slot: mealSlot,
          audience: mealAudience,
          menu_description: mealMenu.trim(),
          serving_time: mealTime.trim() || null,
        },
      })
      setShowMealForm(false)
      setMealMenu('')
      setNotice('Weekly meal timetable updated.')
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save meal timetable')
    } finally {
      setSavingMeal(false)
    }
  }

  const lowStockCount = useMemo(() => items.filter((i) => i.is_low_stock).length, [items])
  const totalAllocated = useMemo(
    () => budgets.reduce((acc, b) => acc + b.allocated_amount, 0),
    [budgets],
  )
  const totalSpent = useMemo(() => budgets.reduce((acc, b) => acc + b.spent_amount, 0), [budgets])

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[#EBE5DD] pb-5">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#C2410C]">
            {canManageCatering ? 'Catering & Bursar Store Control' : 'School Dining Menu'}
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-[#1A1614]">
            {canManageCatering ? 'Whole-School Food Budget & Catering' : 'Weekly Meal Timetable'}
          </h1>
          <p className="mt-1 text-sm text-[#706760]">
            {canManageCatering
              ? 'Track catering budgets against procurement spend, record supplier Stock-In deliveries & kitchen issues, and publish the weekly meal timetable.'
              : 'View the school’s daily and weekly meal schedule for day and boarding learners.'}
          </p>
        </div>

        {canManageCatering && (
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => {
                setTab('inventory')
                setShowTxForm(true)
              }}
              className="sk-btn-primary !text-xs"
            >
              <ArrowDownToLine className="size-3.5" />
              Log Stock-In / Out
            </button>
          </div>
        )}
      </div>

      {/* KPI Strip */}
      {canManageCatering && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="sk-card p-4">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-[#8A7F76]">
              Food Budget Allocated
            </p>
            <p className="mt-1 font-mono text-xl font-bold text-[#1A1614]">
              KES {totalAllocated.toLocaleString()}
            </p>
          </div>
          <div className="sk-card p-4">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-[#8A7F76]">
              Procurement Spend
            </p>
            <p className="mt-1 font-mono text-xl font-bold text-[#C2410C]">
              KES {totalSpent.toLocaleString()}
            </p>
          </div>
          <div className="sk-card p-4">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-[#8A7F76]">
              Store Items Tracked
            </p>
            <p className="mt-1 font-mono text-xl font-bold text-[#1A1614]">{items.length}</p>
          </div>
          <div className="sk-card p-4">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-[#8A7F76]">
              Low Stock Alerts
            </p>
            <p className="mt-1 font-mono text-xl font-bold text-amber-700">{lowStockCount}</p>
          </div>
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}
      {notice && (
        <div className="flex items-center justify-between rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          <span className="flex items-center gap-2">
            <CheckCircle2 className="size-4 shrink-0" />
            {notice}
          </span>
          <button type="button" onClick={() => setNotice(null)} className="text-xs underline">
            Dismiss
          </button>
        </div>
      )}

      {/* Tabs */}
      {canManageCatering && (
        <div className="inline-flex flex-wrap rounded-lg border border-[#E6DFD6] bg-[#FAF8F5] p-1">
          <button
            type="button"
            onClick={() => setTab('budgets')}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold ${
              tab === 'budgets'
                ? 'bg-white text-[#1A1614] shadow-xs ring-1 ring-[#E6DFD6]'
                : 'text-[#706760]'
            }`}
          >
            <Wallet className="size-3.5 text-[#EA580C]" />
            Food Budgets ({budgets.length})
          </button>
          <button
            type="button"
            onClick={() => setTab('inventory')}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold ${
              tab === 'inventory'
                ? 'bg-white text-[#1A1614] shadow-xs ring-1 ring-[#E6DFD6]'
                : 'text-[#706760]'
            }`}
          >
            <Package className="size-3.5 text-[#EA580C]" />
            Stock-In &amp; Store Inventory ({items.length})
          </button>
          <button
            type="button"
            onClick={() => setTab('meals')}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold ${
              tab === 'meals'
                ? 'bg-white text-[#1A1614] shadow-xs ring-1 ring-[#E6DFD6]'
                : 'text-[#706760]'
            }`}
          >
            <UtensilsCrossed className="size-3.5 text-[#EA580C]" />
            Weekly Meal Timetable
          </button>
        </div>
      )}

      {/* TAB 1: FOOD BUDGETS */}
      {canManageCatering && tab === 'budgets' && (
        <div className="space-y-4">
          <div className="flex justify-end">
            <button
              type="button"
              onClick={() => setShowBudgetForm((v) => !v)}
              className="sk-btn-primary !text-xs"
            >
              <Plus className="size-3.5" />
              New Food Budget
            </button>
          </div>

          {showBudgetForm && (
            <form onSubmit={handleCreateBudget} className="sk-card space-y-3 p-5">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-bold text-[#1A1614]">Create Catering Budget</h2>
                <button type="button" onClick={() => setShowBudgetForm(false)}>
                  <X className="size-4 text-[#706760]" />
                </button>
              </div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <input
                  required
                  value={bTitle}
                  onChange={(e) => setBTitle(e.target.value)}
                  placeholder="e.g. Term 1 Whole-School Food Budget"
                  className="sk-input text-xs"
                />
                <select
                  value={bTermId}
                  onChange={(e) => setBTermId(e.target.value)}
                  className="sk-input text-xs"
                >
                  <option value="">General / No specific term</option>
                  {allTerms.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.year_name} · {t.name}
                    </option>
                  ))}
                </select>
                <input
                  required
                  type="number"
                  min={1}
                  value={bAllocated}
                  onChange={(e) => setBAllocated(e.target.value)}
                  placeholder="Allocated Amount (KES)"
                  className="sk-input font-mono text-xs"
                />
              </div>
              <input
                value={bNotes}
                onChange={(e) => setBNotes(e.target.value)}
                placeholder="Notes (e.g. Covers 420 boarders + day lunch program)"
                className="sk-input w-full text-xs"
              />
              <div className="flex justify-end">
                <button type="submit" disabled={savingBudget} className="sk-btn-primary !text-xs">
                  {savingBudget ? 'Saving...' : 'Save Budget'}
                </button>
              </div>
            </form>
          )}

          {loading ? (
            <div className="sk-card p-8 text-center text-sm text-[#706760]">Loading budgets...</div>
          ) : budgets.length === 0 ? (
            <div className="sk-card p-8 text-center text-sm text-[#706760]">
              No catering budgets configured yet.
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {budgets.map((b) => (
                <div key={b.id} className="sk-card space-y-3 p-4">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h3 className="text-sm font-bold text-[#1A1614]">{b.title}</h3>
                      <p className="text-xs text-[#706760]">{b.term_name ?? 'School-wide period'}</p>
                    </div>
                    <span className="rounded bg-[#FFF4EC] px-2 py-0.5 font-mono text-xs font-bold text-[#C2410C]">
                      {b.utilization_percent}% used
                    </span>
                  </div>
                  <div className="h-2 overflow-hidden rounded-full bg-[#F2ECE5]">
                    <div
                      className={`h-full rounded-full ${
                        b.utilization_percent > 90 ? 'bg-red-600' : 'bg-[#EA580C]'
                      }`}
                      style={{ width: `${Math.min(100, b.utilization_percent)}%` }}
                    />
                  </div>
                  <div className="grid grid-cols-3 gap-2 text-xs">
                    <div>
                      <p className="text-[10px] uppercase text-[#8A7F76]">Allocated</p>
                      <p className="font-mono font-bold text-[#1A1614]">
                        KES {b.allocated_amount.toLocaleString()}
                      </p>
                    </div>
                    <div>
                      <p className="text-[10px] uppercase text-[#8A7F76]">Spent</p>
                      <p className="font-mono font-bold text-[#C2410C]">
                        KES {b.spent_amount.toLocaleString()}
                      </p>
                    </div>
                    <div>
                      <p className="text-[10px] uppercase text-[#8A7F76]">Remaining</p>
                      <p className="font-mono font-bold text-emerald-700">
                        KES {b.remaining_amount.toLocaleString()}
                      </p>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* TAB 2: STOCK-IN INVENTORY & TRANSACTIONS */}
      {canManageCatering && tab === 'inventory' && (
        <div className="space-y-4">
          <div className="flex flex-wrap justify-end gap-2">
            {canRecordUsage && (
              <button
                type="button"
                onClick={() => setShowReqForm((v) => !v)}
                className="sk-btn-secondary !text-xs"
              >
                <Plus className="size-3.5 text-[#EA580C]" />
                Request Stock from Store
              </button>
            )}
            <button
              type="button"
              onClick={() => setShowItemForm((v) => !v)}
              className="sk-btn-secondary !text-xs"
            >
              <Plus className="size-3.5 text-[#EA580C]" />
              Add Food Item
            </button>
            {(canReceiveStock || canRecordUsage) && (
              <button
                type="button"
                onClick={() => {
                  setTxType(canReceiveStock ? 'stock_in' : 'stock_out')
                  setShowTxForm((v) => !v)
                }}
                className="sk-btn-primary !text-xs"
              >
                <ArrowDownToLine className="size-3.5" />
                {canReceiveStock && !canRecordUsage
                  ? 'Record Delivery (Stock-In)'
                  : !canReceiveStock && canRecordUsage
                    ? 'Record Kitchen Usage'
                    : 'Record Stock Movement'}
              </button>
            )}
          </div>

          {canRecordUsage && showReqForm && (
            <form onSubmit={handleCreateStockRequest} className="sk-card space-y-3 p-4">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-bold text-[#1A1614]">
                  Request Ingredients from Storekeeper
                </h3>
                <button type="button" onClick={() => setShowReqForm(false)}>
                  <X className="size-4 text-[#706760]" />
                </button>
              </div>
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                <select
                  required
                  value={reqItemId}
                  onChange={(e) => setReqItemId(e.target.value)}
                  className="sk-input text-xs"
                >
                  <option value="">Select food item...</option>
                  {items.map((it) => (
                    <option key={it.id} value={it.id}>
                      {it.name} ({it.current_stock} {it.unit} in store)
                    </option>
                  ))}
                </select>
                <input
                  required
                  type="number"
                  step="0.1"
                  min={0.1}
                  value={reqQty}
                  onChange={(e) => setReqQty(e.target.value)}
                  placeholder="Quantity needed"
                  className="sk-input tabular-nums text-xs"
                />
                <input
                  required
                  value={reqPurpose}
                  onChange={(e) => setReqPurpose(e.target.value)}
                  placeholder="Purpose (e.g. Wednesday lunch githeri)"
                  className="sk-input text-xs"
                />
              </div>
              <div className="flex justify-end">
                <button type="submit" disabled={savingReq} className="sk-btn-primary !text-xs">
                  {savingReq ? 'Submitting...' : 'Submit Stock Request'}
                </button>
              </div>
            </form>
          )}

          {stockRequests.length > 0 && (
            <div className="sk-card p-4">
              <h3 className="mb-2.5 text-xs font-bold text-[#1A1614]">
                Kitchen Stock Requisitions ({stockRequests.filter((r) => r.status === 'pending').length}{' '}
                pending)
              </h3>
              <div className="divide-y divide-[#F0EAE2]">
                {stockRequests.slice(0, 10).map((req) => (
                  <div
                    key={req.id}
                    className="flex flex-wrap items-center justify-between gap-2 py-2 text-xs"
                  >
                    <div>
                      <span className="font-semibold text-[#1A1614]">{req.item_name}</span>{' '}
                      <span className="tabular-nums text-[#5C534C]">
                        {req.quantity_requested} {req.item_unit}
                      </span>{' '}
                      <span className="text-[#706760]">· {req.purpose}</span>
                      <span className="ml-2 text-[11px] text-[#8A7F76]">
                        Requested by {req.requested_by_name ?? 'Catering'}
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      {req.status === 'pending' && canReceiveStock ? (
                        <>
                          <button
                            type="button"
                            onClick={() => void handleFulfillStockRequest(req.id, 'issued')}
                            className="sk-btn-primary !px-2.5 !py-1 !text-[11px]"
                          >
                            Issue Stock
                          </button>
                          <button
                            type="button"
                            onClick={() => void handleFulfillStockRequest(req.id, 'rejected')}
                            className="sk-btn-secondary !px-2.5 !py-1 !text-[11px]"
                          >
                            Reject
                          </button>
                        </>
                      ) : (
                        <span className="rounded bg-[#F7F4F0] px-2 py-0.5 text-[11px] font-medium capitalize text-[#5C534C]">
                          {req.status}
                        </span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {showItemForm && (
            <form onSubmit={handleCreateItem} className="sk-card space-y-3 p-4">
              <h3 className="text-xs font-bold text-[#1A1614]">Add Food Store Item</h3>
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-4">
                <input
                  required
                  value={itemName}
                  onChange={(e) => setItemName(e.target.value)}
                  placeholder="e.g. Maize Flour (Unga)"
                  className="sk-input text-xs"
                />
                <select
                  value={itemCategory}
                  onChange={(e) => setItemCategory(e.target.value as FoodCategory)}
                  className="sk-input text-xs"
                >
                  <option value="grains_cereals">Grains &amp; Cereals</option>
                  <option value="legumes_proteins">Legumes &amp; Proteins</option>
                  <option value="vegetables_fruits">Vegetables &amp; Fruits</option>
                  <option value="dairy">Dairy</option>
                  <option value="oils_spices">Oils &amp; Spices</option>
                  <option value="fuel_utilities">Kitchen Fuel / Gas</option>
                  <option value="other">Other</option>
                </select>
                <input
                  required
                  value={itemUnit}
                  onChange={(e) => setItemUnit(e.target.value)}
                  placeholder="Unit (kg, litres, bags)"
                  className="sk-input text-xs"
                />
                <input
                  type="number"
                  min={0}
                  value={itemReorder}
                  onChange={(e) => setItemReorder(e.target.value)}
                  placeholder="Reorder Alert Level"
                  className="sk-input font-mono text-xs"
                />
              </div>
              <div className="flex justify-end">
                <button type="submit" className="sk-btn-primary !text-xs">
                  Save Store Item
                </button>
              </div>
            </form>
          )}

          {showTxForm && (
            <form onSubmit={handleRecordTransaction} className="sk-card space-y-3 p-4">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-bold text-[#1A1614]">
                  Record Food Delivery (Stock-In) or Kitchen Issue (Stock-Out)
                </h3>
                <button type="button" onClick={() => setShowTxForm(false)}>
                  <X className="size-4 text-[#706760]" />
                </button>
              </div>
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-4">
                <select
                  required
                  value={txItemId}
                  onChange={(e) => setTxItemId(e.target.value)}
                  className="sk-input text-xs"
                >
                  <option value="">Select food item...</option>
                  {items.map((it) => (
                    <option key={it.id} value={it.id}>
                      {it.name} ({it.current_stock} {it.unit})
                    </option>
                  ))}
                </select>
                <select
                  value={txType}
                  onChange={(e) => setTxType(e.target.value as StockTransactionType)}
                  className="sk-input text-xs"
                >
                  {canReceiveStock && (
                    <option value="stock_in">Stock-In (Supplier Delivery)</option>
                  )}
                  {canRecordUsage && (
                    <>
                      <option value="stock_out">Stock-Out (Kitchen Usage)</option>
                      <option value="wastage">Wastage / Spoilage</option>
                    </>
                  )}
                </select>
                <input
                  required
                  type="number"
                  step="0.1"
                  min={0.1}
                  value={txQty}
                  onChange={(e) => setTxQty(e.target.value)}
                  placeholder="Quantity"
                  className="sk-input font-mono text-xs"
                />
                {txType === 'stock_in' && (
                  <input
                    required
                    type="number"
                    min={0}
                    value={txUnitCost}
                    onChange={(e) => setTxUnitCost(e.target.value)}
                    placeholder="Unit Cost (KES)"
                    className="sk-input font-mono text-xs"
                  />
                )}
              </div>
              {txType === 'stock_in' && (
                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                  <select
                    value={txBudgetId}
                    onChange={(e) => setTxBudgetId(e.target.value)}
                    className="sk-input text-xs"
                  >
                    <option value="">Charge to Food Budget (optional)</option>
                    {budgets.map((b) => (
                      <option key={b.id} value={b.id}>
                        {b.title} (Rem: KES {b.remaining_amount.toLocaleString()})
                      </option>
                    ))}
                  </select>
                  <input
                    value={txSupplier}
                    onChange={(e) => setTxSupplier(e.target.value)}
                    placeholder="Supplier Name"
                    className="sk-input text-xs"
                  />
                  <input
                    value={txRef}
                    onChange={(e) => setTxRef(e.target.value)}
                    placeholder="Delivery Note / LPO #"
                    className="sk-input font-mono text-xs"
                  />
                </div>
              )}
              <div className="flex justify-end">
                <button type="submit" disabled={savingTx} className="sk-btn-primary !text-xs">
                  {savingTx ? 'Recording...' : 'Save Stock Movement'}
                </button>
              </div>
            </form>
          )}

          {/* Inventory Stock Table */}
          <div className="sk-card overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#EBE5DD] bg-[#FAF8F5] text-[11px] uppercase tracking-wider text-[#706760]">
                  <tr>
                    <th className="px-4 py-3 font-semibold">Food Item</th>
                    <th className="px-4 py-3 font-semibold">Category</th>
                    <th className="px-4 py-3 text-right font-semibold">Remaining Stock</th>
                    <th className="px-4 py-3 text-right font-semibold">Avg Unit Cost</th>
                    <th className="px-4 py-3 text-right font-semibold">Stock Value</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F2ECE5]">
                  {items.map((it) => (
                    <tr key={it.id} className="hover:bg-[#FAF8F5]/60">
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-[#1A1614]">{it.name}</span>
                          {it.is_low_stock && (
                            <span className="inline-flex items-center gap-1 rounded bg-amber-50 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800">
                              <AlertTriangle className="size-3" /> Low Stock
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="px-4 py-3 capitalize text-[#5C534C]">
                        {it.category.replace(/_/g, ' ')}
                      </td>
                      <td className="px-4 py-3 text-right font-mono font-bold text-[#1A1614]">
                        {it.current_stock.toLocaleString()} {it.unit}
                      </td>
                      <td className="px-4 py-3 text-right font-mono text-[#5C534C]">
                        KES {it.average_unit_cost.toLocaleString()}
                      </td>
                      <td className="px-4 py-3 text-right font-mono font-semibold text-[#C2410C]">
                        KES {it.estimated_stock_value.toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Recent Stock Movements */}
          {transactions.length > 0 && (
            <div className="sk-card p-4">
              <h3 className="mb-3 text-xs font-bold uppercase tracking-wide text-[#706760]">
                Recent Deliveries &amp; Kitchen Issues
              </h3>
              <div className="divide-y divide-[#F2ECE5] text-xs">
                {transactions.slice(0, 12).map((tx) => (
                  <div key={tx.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                    <div className="flex items-center gap-2">
                      {tx.transaction_type === 'stock_in' ? (
                        <ArrowDownToLine className="size-3.5 text-emerald-600" />
                      ) : (
                        <ArrowUpFromLine className="size-3.5 text-amber-600" />
                      )}
                      <span className="font-semibold text-[#1A1614]">{tx.item_name}</span>
                      <span className="font-mono text-[#5C534C]">
                        {tx.transaction_type === 'stock_in' ? '+' : '-'}
                        {tx.quantity} {tx.item_unit}
                      </span>
                      {tx.supplier_name && (
                        <span className="text-[#706760]">· {tx.supplier_name}</span>
                      )}
                    </div>
                    <div className="font-mono text-[#5C534C]">
                      {tx.total_cost > 0 ? `KES ${tx.total_cost.toLocaleString()} · ` : ''}
                      {tx.transaction_date}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 3: WEEKLY MEAL TIMETABLE */}
      {tab === 'meals' && (
        <div className="space-y-4">
          {canRecordUsage && (
            <div className="flex justify-end">
              <button
                type="button"
                onClick={() => setShowMealForm((v) => !v)}
                className="sk-btn-primary !text-xs"
              >
                <Plus className="size-3.5" />
                Set / Edit Meal Slot
              </button>
            </div>
          )}

          {canRecordUsage && showMealForm && (
            <form onSubmit={handleSaveMeal} className="sk-card space-y-3 p-4">
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-4">
                <select
                  value={mealDay}
                  onChange={(e) => setMealDay(Number(e.target.value))}
                  className="sk-input text-xs"
                >
                  {DAYS.map((d) => (
                    <option key={d.num} value={d.num}>
                      {d.label}
                    </option>
                  ))}
                </select>
                <select
                  value={mealSlot}
                  onChange={(e) => setMealSlot(e.target.value as MealSlot)}
                  className="sk-input text-xs"
                >
                  {MEAL_SLOTS.map((s) => (
                    <option key={s.key} value={s.key}>
                      {s.label}
                    </option>
                  ))}
                </select>
                <select
                  value={mealAudience}
                  onChange={(e) => setMealAudience(e.target.value as 'all' | 'boarding' | 'day')}
                  className="sk-input text-xs"
                >
                  <option value="all">All Learners</option>
                  <option value="boarding">Boarders Only</option>
                  <option value="day">Day Scholars</option>
                </select>
                <input
                  value={mealTime}
                  onChange={(e) => setMealTime(e.target.value)}
                  placeholder="Serving Time (13:00)"
                  className="sk-input font-mono text-xs"
                />
              </div>
              <div className="flex gap-2">
                <input
                  required
                  value={mealMenu}
                  onChange={(e) => setMealMenu(e.target.value)}
                  placeholder="Menu description (e.g. Githeri with Avocado & Seasonal Fruit)"
                  className="sk-input flex-1 text-xs"
                />
                <button type="submit" disabled={savingMeal} className="sk-btn-primary !text-xs">
                  {savingMeal ? 'Saving...' : 'Save Slot'}
                </button>
              </div>
            </form>
          )}

          <div className="sk-card overflow-x-auto">
            <table className="w-full min-w-[680px] text-left text-xs">
              <thead className="border-b border-[#EBE5DD] bg-[#FAF8F5] text-[11px] uppercase tracking-wider text-[#706760]">
                <tr>
                  <th className="w-28 px-3 py-3 font-semibold">Day</th>
                  {MEAL_SLOTS.map((s) => (
                    <th key={s.key} className="px-3 py-3 font-semibold">
                      {s.label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F2ECE5]">
                {DAYS.map((day) => (
                  <tr key={day.num} className="align-top">
                    <td className="px-3 py-3 font-bold text-[#1A1614]">{day.label}</td>
                    {MEAL_SLOTS.map((slot) => {
                      const matches = meals.filter(
                        (m) => m.day_of_week === day.num && m.meal_slot === slot.key,
                      )
                      return (
                        <td key={slot.key} className="px-3 py-3">
                          {matches.length === 0 ? (
                            <span className="text-[#C4BBB2]">—</span>
                          ) : (
                            <div className="space-y-1.5">
                              {matches.map((m) => (
                                <div
                                  key={m.id}
                                  className="rounded-lg border border-[#EBE5DD] bg-[#FAF8F5] p-2"
                                >
                                  <p className="font-medium text-[#1A1614]">{m.menu_description}</p>
                                  <p className="mt-0.5 font-mono text-[10px] text-[#706760]">
                                    {m.serving_time ?? ''}
                                    {m.audience !== 'all' ? ` · ${m.audience}` : ''}
                                  </p>
                                </div>
                              ))}
                            </div>
                          )}
                        </td>
                      )
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
