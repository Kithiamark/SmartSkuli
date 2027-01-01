import {
  Building2,
  CalendarClock,
  CheckCircle2,
  CreditCard,
  FileText,
  Landmark,
  Layers,
  Plus,
  Printer,
  RefreshCw,
  Settings2,
  Smartphone,
  Trash2,
  X,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'

import { useAuth } from '../../app/AuthContext'
import { apiRequest } from '../../lib/api'
import type {
  AcademicYearOut,
  FeeAdjustmentRequestOut,
  FeeAdjustmentType,
  FeePaymentOut,
  FeeStructureOut,
  FeeVoteHeadItem,
  FinanceSummaryOut,
  GenerateTermInvoicesResult,
  GradeLevelOut,
  InvoiceStatus,
  MpesaChannelType,
  MpesaMode,
  PaymentChannel,
  PaymentConfigOut,
  StudentFeeInvoiceOut,
  StudentFinancialStatementOut,
  StudentListItem,
} from '../../lib/types'

type TabKey = 'invoices' | 'payments' | 'approvals' | 'structures' | 'config'
type PayModalMethod = 'mpesa_stk' | 'visa' | 'bank_transfer' | 'cash'

function invoiceBadge(status: InvoiceStatus): string {
  if (status === 'paid') return 'bg-emerald-50 text-emerald-800 border-emerald-200'
  if (status === 'overdue') return 'bg-red-50 text-red-700 border-red-200'
  if (status === 'extended') return 'bg-violet-50 text-violet-700 border-violet-200'
  if (status === 'partial') return 'bg-amber-50 text-amber-800 border-amber-200'
  return 'bg-stone-100 text-[#5C534C] border-stone-200'
}

export function FinancePage() {
  const { user, activeMembership, activeSchoolId } = useAuth()
  const isGuardian = activeMembership?.role === 'guardian'
  const isBursarOrAdmin =
    Boolean(user?.is_platform_admin) ||
    activeMembership?.role === 'school_admin' ||
    activeMembership?.role === 'principal' ||
    activeMembership?.role === 'bursar'
  const isPrincipal = activeMembership?.role === 'principal' && !user?.is_platform_admin

  const [tab, setTab] = useState<TabKey>('invoices')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const [years, setYears] = useState<AcademicYearOut[]>([])
  const [grades, setGrades] = useState<GradeLevelOut[]>([])
  const [students, setStudents] = useState<StudentListItem[]>([])
  const [selectedTermId, setSelectedTermId] = useState('')
  const [arrearsOnly, setArrearsOnly] = useState(false)

  const [summary, setSummary] = useState<FinanceSummaryOut | null>(null)
  const [config, setConfig] = useState<PaymentConfigOut | null>(null)
  const [structures, setStructures] = useState<FeeStructureOut[]>([])
  const [invoices, setInvoices] = useState<StudentFeeInvoiceOut[]>([])
  const [payments, setPayments] = useState<FeePaymentOut[]>([])
  const [adjustments, setAdjustments] = useState<FeeAdjustmentRequestOut[]>([])
  const [generating, setGenerating] = useState(false)

  // Waiver / Reversal Request Form (Bursar -> Principal approval)
  const [showAdjForm, setShowAdjForm] = useState(false)
  const [adjType, setAdjType] = useState<FeeAdjustmentType>('waiver')
  const [adjStudentId, setAdjStudentId] = useState('')
  const [adjInvoiceId, setAdjInvoiceId] = useState('')
  const [adjPaymentId, setAdjPaymentId] = useState('')
  const [adjAmount, setAdjAmount] = useState('')
  const [adjReason, setAdjReason] = useState('')
  const [savingAdj, setSavingAdj] = useState(false)

  // Fee Structure Creation
  const [showNewStructure, setShowNewStructure] = useState(false)
  const [fsName, setFsName] = useState('')
  const [fsGradeId, setFsGradeId] = useState('')
  const [fsBoarding, setFsBoarding] = useState<'all' | 'day' | 'boarding'>('all')
  const [fsDueDate, setFsDueDate] = useState('')
  const [fsItems, setFsItems] = useState<FeeVoteHeadItem[]>([
    { vote_head: 'Tuition & Learning Materials', amount: 22000, category: 'tuition' },
    { vote_head: 'Activity & Examinations', amount: 3500, category: 'exam' },
  ])
  const [savingStructure, setSavingStructure] = useState(false)

  // Payment Modal (STK Push / Visa / Bank / Cash)
  const [payInvoice, setPayInvoice] = useState<StudentFeeInvoiceOut | null>(null)
  const [payMethod, setPayMethod] = useState<PayModalMethod>('mpesa_stk')
  const [payAmount, setPayAmount] = useState('')
  const [payPhone, setPayPhone] = useState('0712345678')
  const [payPayerName, setPayPayerName] = useState('')
  const [payRef, setPayRef] = useState('')
  const [payBankName, setPayBankName] = useState('KCB Bank')
  const [payCardLast4, setPayCardLast4] = useState('4242')
  const [submittingPayment, setSubmittingPayment] = useState(false)

  // Installment Plan Modal
  const [instInvoice, setInstInvoice] = useState<StudentFeeInvoiceOut | null>(null)
  const [instRows, setInstRows] = useState<
    Array<{ label: string; amount_due: string; due_date: string }>
  >([])
  const [savingInstallments, setSavingInstallments] = useState(false)

  // Extended Payment Period Modal
  const [extInvoice, setExtInvoice] = useState<StudentFeeInvoiceOut | null>(null)
  const [extDate, setExtDate] = useState('')
  const [extReason, setExtReason] = useState('')
  const [extNotify, setExtNotify] = useState(true)
  const [savingExtension, setSavingExtension] = useState(false)

  // Student Statement Modal
  const [statement, setStatement] = useState<StudentFinancialStatementOut | null>(null)

  // Reconcile Unmatched Payment Modal
  const [reconcilePayment, setReconcilePayment] = useState<FeePaymentOut | null>(null)
  const [reconcileStudentId, setReconcileStudentId] = useState('')

  // C2B Simulator (for local testing of Paybill/Till webhook)
  const [showC2bSim, setShowC2bSim] = useState(false)
  const [c2bRef, setC2bRef] = useState('')
  const [c2bAmount, setC2bAmount] = useState('10000')
  const [c2bPhone, setC2bPhone] = useState('254712345678')
  const [c2bPayer, setC2bPayer] = useState('Grace Wanjiku')
  const [simulatingC2b, setSimulatingC2b] = useState(false)

  // Payment Config Form State
  const [cfgMpesaEnabled, setCfgMpesaEnabled] = useState(true)
  const [cfgMpesaMode, setCfgMpesaMode] = useState<MpesaMode>('sandbox_mock')
  const [cfgMpesaChannel, setCfgMpesaChannel] = useState<MpesaChannelType>('paybill')
  const [cfgShortcode, setCfgShortcode] = useState('')
  const [cfgTill, setCfgTill] = useState('')
  const [cfgPrefix, setCfgPrefix] = useState('')
  const [cfgKey, setCfgKey] = useState('')
  const [cfgSecret, setCfgSecret] = useState('')
  const [cfgPasskey, setCfgPasskey] = useState('')
  const [cfgBankName, setCfgBankName] = useState('')
  const [cfgBankBranch, setCfgBankBranch] = useState('')
  const [cfgBankAccName, setCfgBankAccName] = useState('')
  const [cfgBankAccNo, setCfgBankAccNo] = useState('')
  const [cfgBankSwift, setCfgBankSwift] = useState('')
  const [cfgVisaEnabled, setCfgVisaEnabled] = useState(true)
  const [cfgVisaMerchant, setCfgVisaMerchant] = useState('')
  const [cfgVisaKey, setCfgVisaKey] = useState('')
  const [savingConfig, setSavingConfig] = useState(false)

  const allTerms = useMemo(
    () => years.flatMap((y) => y.terms.map((t) => ({ ...t, year_name: y.name }))),
    [years],
  )

  const loadBootstrap = useCallback(async () => {
    if (!activeSchoolId) return
    try {
      const [yearData, gradeData, studentData, cfgData] = await Promise.all([
        apiRequest<AcademicYearOut[]>('/api/v1/academics/years', { requireSchool: true }).catch(
          () => [],
        ),
        apiRequest<GradeLevelOut[]>('/api/v1/academics/grade-levels', {
          requireSchool: true,
        }).catch(() => []),
        isBursarOrAdmin
          ? apiRequest<StudentListItem[]>('/api/v1/students', { requireSchool: true }).catch(
              () => [],
            )
          : Promise.resolve([]),
        apiRequest<PaymentConfigOut>('/api/v1/finance/payment-config', { requireSchool: true }),
      ])
      setYears(yearData)
      setGrades(gradeData)
      setStudents(studentData)
      setConfig(cfgData)
      setCfgMpesaEnabled(cfgData.mpesa_enabled)
      setCfgMpesaMode(cfgData.mpesa_mode)
      setCfgMpesaChannel(cfgData.mpesa_channel_type)
      setCfgShortcode(cfgData.mpesa_shortcode ?? '')
      setCfgTill(cfgData.mpesa_till_number ?? '')
      setCfgPrefix(cfgData.mpesa_account_prefix ?? '')
      setCfgBankName(cfgData.bank_name ?? '')
      setCfgBankBranch(cfgData.bank_branch ?? '')
      setCfgBankAccName(cfgData.bank_account_name ?? '')
      setCfgBankAccNo(cfgData.bank_account_number ?? '')
      setCfgBankSwift(cfgData.bank_paybill_or_swift ?? '')
      setCfgVisaEnabled(cfgData.visa_enabled)
      setCfgVisaMerchant(cfgData.visa_merchant_id ?? '')

      const terms = yearData.flatMap((y) => y.terms)
      const current = terms.find((t) => t.is_current) ?? terms[0]
      if (current) setSelectedTermId((prev) => prev || current.id)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load finance settings')
    }
  }, [activeSchoolId, isBursarOrAdmin])

  const loadFinanceData = useCallback(async () => {
    if (!activeSchoolId) return
    setLoading(true)
    setError(null)
    try {
      const invQs = new URLSearchParams()
      if (selectedTermId) invQs.set('term_id', selectedTermId)
      if (arrearsOnly) invQs.set('arrears_only', 'true')
      const sumQs = selectedTermId ? `?term_id=${selectedTermId}` : ''
      const fsQs = selectedTermId ? `?term_id=${selectedTermId}` : ''

      const [invData, payData, fsData, sumData, adjData] = await Promise.all([
        apiRequest<StudentFeeInvoiceOut[]>(`/api/v1/finance/invoices?${invQs}`, {
          requireSchool: true,
        }),
        apiRequest<FeePaymentOut[]>('/api/v1/finance/payments', { requireSchool: true }),
        apiRequest<FeeStructureOut[]>(`/api/v1/finance/fee-structures${fsQs}`, {
          requireSchool: true,
        }),
        isBursarOrAdmin
          ? apiRequest<FinanceSummaryOut>(`/api/v1/finance/summary${sumQs}`, {
              requireSchool: true,
            })
          : Promise.resolve(null),
        isBursarOrAdmin
          ? apiRequest<FeeAdjustmentRequestOut[]>('/api/v1/finance/adjustments', {
              requireSchool: true,
            }).catch(() => [])
          : Promise.resolve([]),
      ])
      setInvoices(invData)
      setPayments(payData)
      setStructures(fsData)
      setSummary(sumData)
      setAdjustments(adjData)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load fee records')
    } finally {
      setLoading(false)
    }
  }, [activeSchoolId, selectedTermId, arrearsOnly, isBursarOrAdmin])

  useEffect(() => {
    void loadBootstrap()
  }, [loadBootstrap])

  useEffect(() => {
    void loadFinanceData()
  }, [loadFinanceData])

  async function handleGenerateTermInvoices() {
    if (!selectedTermId) {
      setError('Select an academic term first.')
      return
    }
    setGenerating(true)
    setError(null)
    try {
      const res = await apiRequest<GenerateTermInvoicesResult>(
        '/api/v1/finance/invoices/generate-term',
        {
          method: 'POST',
          requireSchool: true,
          body: { term_id: selectedTermId, include_transport: true },
        },
      )
      setNotice(
        `Generated ${res.invoices_created} unified invoice(s) totaling KES ${res.total_billed_amount.toLocaleString()} (${res.transport_included_count} included transport fees; ${res.skipped_existing} already billed).`,
      )
      await loadFinanceData()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to generate term invoices')
    } finally {
      setGenerating(false)
    }
  }

  async function handleCreateStructure(e: React.FormEvent) {
    e.preventDefault()
    if (!selectedTermId) {
      setError('Select a term first.')
      return
    }
    setSavingStructure(true)
    setError(null)
    try {
      await apiRequest('/api/v1/finance/fee-structures', {
        method: 'POST',
        requireSchool: true,
        body: {
          term_id: selectedTermId,
          grade_level_id: fsGradeId || null,
          name: fsName.trim(),
          boarding_status: fsBoarding,
          due_date: fsDueDate || null,
          items: fsItems.filter((i) => i.vote_head.trim().length >= 2),
        },
      })
      setShowNewStructure(false)
      setFsName('')
      setNotice('Fee structure created.')
      await loadFinanceData()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save fee structure')
    } finally {
      setSavingStructure(false)
    }
  }

  async function handleDeleteStructure(id: string) {
    if (!window.confirm('Delete this fee structure?')) return
    try {
      await apiRequest(`/api/v1/finance/fee-structures/${id}`, {
        method: 'DELETE',
        requireSchool: true,
      })
      await loadFinanceData()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete fee structure')
    }
  }

  function openPayModal(inv: StudentFeeInvoiceOut) {
    setPayInvoice(inv)
    setPayMethod('mpesa_stk')
    setPayAmount(String(inv.balance > 0 ? inv.balance : inv.total_billed))
    setPayPayerName(user?.full_name ?? '')
    setPayRef('')
  }

  async function handleSubmitPayment(e: React.FormEvent) {
    e.preventDefault()
    if (!payInvoice) return
    setSubmittingPayment(true)
    setError(null)
    try {
      let receipt: FeePaymentOut
      if (payMethod === 'mpesa_stk') {
        receipt = await apiRequest<FeePaymentOut>('/api/v1/finance/payments/mpesa-stk', {
          method: 'POST',
          requireSchool: true,
          body: {
            student_id: payInvoice.student_id,
            invoice_id: payInvoice.id,
            phone: payPhone,
            amount: Number(payAmount),
            payer_name: payPayerName || null,
            auto_complete_mock: true,
          },
        })
      } else if (payMethod === 'visa') {
        receipt = await apiRequest<FeePaymentOut>('/api/v1/finance/payments/visa', {
          method: 'POST',
          requireSchool: true,
          body: {
            student_id: payInvoice.student_id,
            invoice_id: payInvoice.id,
            amount: Number(payAmount),
            cardholder_name: payPayerName || 'Parent Cardholder',
            card_last4: payCardLast4,
          },
        })
      } else {
        const channel: PaymentChannel = payMethod === 'bank_transfer' ? 'bank_transfer' : 'cash'
        receipt = await apiRequest<FeePaymentOut>('/api/v1/finance/payments/manual', {
          method: 'POST',
          requireSchool: true,
          body: {
            student_id: payInvoice.student_id,
            invoice_id: payInvoice.id,
            channel,
            amount: Number(payAmount),
            external_reference: payRef.trim() || null,
            bank_name: payMethod === 'bank_transfer' ? payBankName : null,
            payer_name: payPayerName || null,
          },
        })
      }
      setPayInvoice(null)
      setNotice(
        `Payment receipt ${receipt.receipt_number} recorded (KES ${receipt.amount.toLocaleString()}) — Parent notified via In-App & WhatsApp.`,
      )
      await loadFinanceData()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Payment failed')
    } finally {
      setSubmittingPayment(false)
    }
  }

  function openInstallmentsModal(inv: StudentFeeInvoiceOut) {
    setInstInvoice(inv)
    if (inv.installments.length > 0) {
      setInstRows(
        inv.installments.map((i) => ({
          label: i.label,
          amount_due: String(i.amount_due),
          due_date: i.due_date,
        })),
      )
    } else {
      const part1 = Math.round(inv.total_billed * 0.4)
      const part2 = Math.round(inv.total_billed * 0.3)
      const part3 = Math.max(1, Math.round(inv.total_billed - part1 - part2))
      const baseDate = inv.due_date || new Date().toISOString().slice(0, 10)
      setInstRows([
        { label: 'Installment 1 — Reporting Day (40%)', amount_due: String(part1), due_date: baseDate },
        { label: 'Installment 2 — Mid-Term (30%)', amount_due: String(part2), due_date: baseDate },
        { label: 'Installment 3 — Pre-Exams (30%)', amount_due: String(part3), due_date: baseDate },
      ])
    }
  }

  async function handleSaveInstallments(e: React.FormEvent) {
    e.preventDefault()
    if (!instInvoice) return
    setSavingInstallments(true)
    setError(null)
    try {
      await apiRequest(`/api/v1/finance/invoices/${instInvoice.id}/installments`, {
        method: 'POST',
        requireSchool: true,
        body: {
          installments: instRows.map((r) => ({
            label: r.label.trim(),
            amount_due: Number(r.amount_due),
            due_date: r.due_date,
          })),
        },
      })
      setInstInvoice(null)
      setNotice('Installment schedule saved and matched against paid amounts.')
      await loadFinanceData()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save installment schedule')
    } finally {
      setSavingInstallments(false)
    }
  }

  async function handleSaveExtension(e: React.FormEvent) {
    e.preventDefault()
    if (!extInvoice) return
    setSavingExtension(true)
    setError(null)
    try {
      await apiRequest(`/api/v1/finance/invoices/${extInvoice.id}/extend`, {
        method: 'PATCH',
        requireSchool: true,
        body: {
          extended_due_date: extDate,
          reason: extReason.trim(),
          notify_guardian: extNotify,
        },
      })
      setExtInvoice(null)
      setExtReason('')
      setNotice('Extended payment period approved and parent notified.')
      await loadFinanceData()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to approve payment extension')
    } finally {
      setSavingExtension(false)
    }
  }

  async function openStudentStatement(studentId: string) {
    setError(null)
    try {
      const data = await apiRequest<StudentFinancialStatementOut>(
        `/api/v1/finance/students/${studentId}/statement`,
        { requireSchool: true },
      )
      setStatement(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load student statement')
    }
  }

  async function handleSimulateC2b(e: React.FormEvent) {
    e.preventDefault()
    setSimulatingC2b(true)
    setError(null)
    try {
      const transId = `C2B${Math.random().toString(36).slice(2, 9).toUpperCase()}`
      const res = await apiRequest<{ ResultDesc: string; status?: string }>(
        '/api/v1/finance/webhooks/mpesa/c2b',
        {
          method: 'POST',
          requireSchool: true,
          body: {
            TransactionType: cfgMpesaChannel === 'till' ? 'Buy Goods' : 'Pay Bill',
            TransID: transId,
            TransAmount: c2bAmount,
            BusinessShortCode: cfgShortcode || '174379',
            BillRefNumber: c2bRef.trim(),
            MSISDN: c2bPhone.trim(),
            FirstName: c2bPayer.trim(),
          },
        },
      )
      setShowC2bSim(false)
      setNotice(
        `M-Pesa C2B callback (${transId}) processed — Status: ${res.status ?? res.ResultDesc}.`,
      )
      await loadFinanceData()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'C2B simulation failed')
    } finally {
      setSimulatingC2b(false)
    }
  }

  async function handleReconcileSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!reconcilePayment || !reconcileStudentId) return
    setError(null)
    try {
      await apiRequest(`/api/v1/finance/payments/${reconcilePayment.id}/reconcile`, {
        method: 'POST',
        requireSchool: true,
        body: { student_id: reconcileStudentId },
      })
      setReconcilePayment(null)
      setReconcileStudentId('')
      setNotice('Unmatched payment reconciled and credited to learner ledger.')
      await loadFinanceData()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Reconciliation failed')
    }
  }

  async function handleSubmitAdjustment(e: React.FormEvent) {
    e.preventDefault()
    if (!adjStudentId) return
    setSavingAdj(true)
    setError(null)
    try {
      await apiRequest('/api/v1/finance/adjustments', {
        method: 'POST',
        requireSchool: true,
        body: {
          request_type: adjType,
          student_id: adjStudentId,
          invoice_id: adjType === 'waiver' ? adjInvoiceId || null : null,
          payment_id: adjType === 'reversal' ? adjPaymentId || null : null,
          amount: Number(adjAmount),
          reason: adjReason.trim(),
        },
      })
      setShowAdjForm(false)
      setAdjReason('')
      setAdjAmount('')
      setNotice('Fee adjustment submitted to the Principal for approval.')
      await loadFinanceData()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to submit adjustment request')
    } finally {
      setSavingAdj(false)
    }
  }

  async function handleReviewAdjustment(requestId: string, decision: 'approved' | 'rejected') {
    setError(null)
    try {
      const notes = window.prompt(`Optional review notes (${decision}):`) ?? undefined
      await apiRequest(`/api/v1/finance/adjustments/${requestId}/review`, {
        method: 'PATCH',
        requireSchool: true,
        body: { decision, review_notes: notes },
      })
      setNotice(`Adjustment request ${decision}.`)
      await loadFinanceData()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to review adjustment request')
    }
  }

  async function handleSaveConfig(e: React.FormEvent) {
    e.preventDefault()
    setSavingConfig(true)
    setError(null)
    try {
      const updated = await apiRequest<PaymentConfigOut>('/api/v1/finance/payment-config', {
        method: 'PUT',
        requireSchool: true,
        body: {
          mpesa_enabled: cfgMpesaEnabled,
          mpesa_mode: cfgMpesaMode,
          mpesa_channel_type: cfgMpesaChannel,
          mpesa_shortcode: cfgShortcode.trim() || null,
          mpesa_till_number: cfgTill.trim() || null,
          mpesa_account_prefix: cfgPrefix.trim() || null,
          mpesa_consumer_key: cfgKey.trim() || null,
          mpesa_consumer_secret: cfgSecret.trim() || null,
          mpesa_passkey: cfgPasskey.trim() || null,
          bank_enabled: true,
          bank_name: cfgBankName.trim() || null,
          bank_branch: cfgBankBranch.trim() || null,
          bank_account_name: cfgBankAccName.trim() || null,
          bank_account_number: cfgBankAccNo.trim() || null,
          bank_paybill_or_swift: cfgBankSwift.trim() || null,
          visa_enabled: cfgVisaEnabled,
          visa_mode: 'sandbox_mock',
          visa_merchant_id: cfgVisaMerchant.trim() || null,
          visa_api_key: cfgVisaKey.trim() || null,
        },
      })
      setConfig(updated)
      setCfgKey('')
      setCfgSecret('')
      setCfgPasskey('')
      setCfgVisaKey('')
      setNotice('School payment channels saved (API secrets encrypted at rest with Fernet).')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save payment configuration')
    } finally {
      setSavingConfig(false)
    }
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="no-print flex flex-wrap items-end justify-between gap-4 border-b border-[#EBE5DD] pb-5">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#C2410C]">
            {isGuardian ? 'Parent Fee Portal' : 'Bursar Financial Engine'}
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-[#1A1614]">
            {isGuardian
              ? 'Fee Balances, M-Pesa & Statements'
              : 'Fees, Multi-Channel Payments & Arrears'}
          </h1>
          <p className="mt-1 text-sm text-[#706760]">
            {isGuardian
              ? 'Review unified termly fee balances (tuition, boarding, and transport), pay via M-Pesa or Visa, and print statements.'
              : 'Unified billing across tuition, boarding/day, and transport routes with M-Pesa Paybill/Till, Bank, Visa, installment plans, and grace extensions.'}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={selectedTermId}
            onChange={(e) => setSelectedTermId(e.target.value)}
            className="sk-input !py-1.5 text-xs font-medium"
          >
            <option value="">All Terms</option>
            {allTerms.map((t) => (
              <option key={t.id} value={t.id}>
                {t.year_name} · {t.name}
              </option>
            ))}
          </select>

          {isBursarOrAdmin && (
            <button
              type="button"
              disabled={generating || !selectedTermId}
              onClick={() => void handleGenerateTermInvoices()}
              className="sk-btn-primary !py-1.5 !text-xs"
            >
              <RefreshCw className={`size-3.5 ${generating ? 'animate-spin' : ''}`} />
              {generating ? 'Billing...' : 'Generate Term Invoices'}
            </button>
          )}
        </div>
      </div>

      {/* Bursar KPI Strip */}
      {isBursarOrAdmin && summary && (
        <div className="no-print grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="sk-card p-4">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-[#8A7F76]">
              Total Billed
            </p>
            <p className="mt-1 font-mono text-xl font-bold text-[#1A1614]">
              KES {summary.total_billed.toLocaleString()}
            </p>
            <p className="mt-0.5 text-[11px] text-[#706760]">{summary.invoices_count} invoices</p>
          </div>
          <div className="sk-card p-4">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-[#8A7F76]">
              Collected
            </p>
            <p className="mt-1 font-mono text-xl font-bold text-emerald-700">
              KES {summary.total_collected.toLocaleString()}
            </p>
            <p className="mt-0.5 text-[11px] text-[#706760]">
              {summary.collection_rate_percent}% collection rate
            </p>
          </div>
          <div className="sk-card p-4">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-[#8A7F76]">
              Total Arrears
            </p>
            <p className="mt-1 font-mono text-xl font-bold text-[#C2410C]">
              KES {summary.total_arrears.toLocaleString()}
            </p>
            <p className="mt-0.5 text-[11px] text-[#706760]">
              {summary.overdue_count} overdue · {summary.extended_count} extended
            </p>
          </div>
          <div className="sk-card p-4">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-[#8A7F76]">
              Unmatched Deposits
            </p>
            <p className="mt-1 font-mono text-xl font-bold text-[#1A1614]">
              {summary.unmatched_payments_count}
            </p>
            <p className="mt-0.5 text-[11px] text-[#706760]">Pending Bursar reconciliation</p>
          </div>
        </div>
      )}

      {/* Payment Instructions Banner for Parents */}
      {isGuardian && config && (
        <div className="no-print sk-card grid grid-cols-1 gap-3 bg-[#FAF8F5] p-4 text-xs sm:grid-cols-3">
          <div>
            <p className="font-semibold text-[#C2410C]">
              M-Pesa ({config.mpesa_channel_type === 'till' ? 'Buy Goods Till' : 'Paybill'})
            </p>
            <p className="mt-0.5 font-mono font-bold text-[#1A1614]">
              {config.mpesa_channel_type === 'till'
                ? `Till: ${config.mpesa_till_number || config.mpesa_shortcode || '174379'}`
                : `Paybill: ${config.mpesa_shortcode || '174379'}`}
            </p>
            <p className="text-[#706760]">Account: Student Admission Number</p>
          </div>
          <div>
            <p className="font-semibold text-[#1A1614]">Bank Transfer</p>
            <p className="mt-0.5 font-medium text-[#2E2824]">
              {config.bank_name || 'School Bank Account'}
              {config.bank_branch ? ` · ${config.bank_branch}` : ''}
            </p>
            <p className="font-mono text-[#706760]">
              {config.bank_account_number || 'Contact Bursar for A/C'}
            </p>
          </div>
          <div>
            <p className="font-semibold text-[#1A1614]">Instant Online Checkout</p>
            <p className="mt-0.5 text-[#5C534C]">
              Click <strong>Pay Now</strong> on any invoice below to pay via M-Pesa STK Push or
              Visa Card.
            </p>
          </div>
        </div>
      )}

      {error && (
        <div className="no-print rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}
      {notice && (
        <div className="no-print flex items-center justify-between rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          <span className="flex items-center gap-2">
            <CheckCircle2 className="size-4 shrink-0" />
            {notice}
          </span>
          <button type="button" onClick={() => setNotice(null)} className="text-xs underline">
            Dismiss
          </button>
        </div>
      )}

      {/* Navigation Tabs */}
      <div className="no-print flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex flex-wrap rounded-lg border border-[#E6DFD6] bg-[#FAF8F5] p-1">
          <button
            type="button"
            onClick={() => setTab('invoices')}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold ${
              tab === 'invoices'
                ? 'bg-white text-[#1A1614] shadow-xs ring-1 ring-[#E6DFD6]'
                : 'text-[#706760]'
            }`}
          >
            <FileText className="size-3.5 text-[#EA580C]" />
            Invoices &amp; Balances ({invoices.length})
          </button>
          <button
            type="button"
            onClick={() => setTab('payments')}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold ${
              tab === 'payments'
                ? 'bg-white text-[#1A1614] shadow-xs ring-1 ring-[#E6DFD6]'
                : 'text-[#706760]'
            }`}
          >
            <CreditCard className="size-3.5 text-[#EA580C]" />
            Payments &amp; Receipts ({payments.length})
          </button>
          {isBursarOrAdmin && (
            <>
              <button
                type="button"
                onClick={() => setTab('approvals')}
                className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold ${
                  tab === 'approvals'
                    ? 'bg-white text-[#1A1614] shadow-xs ring-1 ring-[#E6DFD6]'
                    : 'text-[#706760]'
                }`}
              >
                <CheckCircle2 className="size-3.5 text-[#EA580C]" />
                Waivers &amp; Reversals (
                {adjustments.filter((a) => a.status === 'pending').length})
              </button>
              <button
                type="button"
                onClick={() => setTab('structures')}
                className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold ${
                  tab === 'structures'
                    ? 'bg-white text-[#1A1614] shadow-xs ring-1 ring-[#E6DFD6]'
                    : 'text-[#706760]'
                }`}
              >
                <Layers className="size-3.5 text-[#EA580C]" />
                Fee Structures ({structures.length})
              </button>
              <button
                type="button"
                onClick={() => setTab('config')}
                className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold ${
                  tab === 'config'
                    ? 'bg-white text-[#1A1614] shadow-xs ring-1 ring-[#E6DFD6]'
                    : 'text-[#706760]'
                }`}
              >
                <Settings2 className="size-3.5 text-[#EA580C]" />
                M-Pesa / Bank / Visa Setup
              </button>
            </>
          )}
        </div>

        {tab === 'invoices' && isBursarOrAdmin && (
          <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-[#5C534C]">
            <input
              type="checkbox"
              checked={arrearsOnly}
              onChange={(e) => setArrearsOnly(e.target.checked)}
              className="rounded border-[#CFC5B9] accent-[#EA580C]"
            />
            Show Arrears Only
          </label>
        )}
      </div>

      {/* TAB 1: INVOICES & BALANCES */}
      {tab === 'invoices' && (
        <div className="no-print sk-card overflow-hidden">
          {loading ? (
            <div className="p-8 text-center text-sm text-[#706760]">Loading fee invoices...</div>
          ) : invoices.length === 0 ? (
            <div className="p-8 text-center text-sm text-[#706760]">
              No invoices found for this term yet.{' '}
              {isBursarOrAdmin &&
                'Create a Fee Structure first, then click "Generate Term Invoices".'}
            </div>
          ) : (
            <div className="divide-y divide-[#F2ECE5]">
              {invoices.map((inv) => (
                <div
                  key={inv.id}
                  className="flex flex-wrap items-start justify-between gap-4 p-4 hover:bg-[#FAF8F5]/60"
                >
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs font-bold text-[#C2410C]">
                        {inv.invoice_number}
                      </span>
                      <span className="text-sm font-bold text-[#1A1614]">{inv.student_name}</span>
                      <span className="font-mono text-[11px] text-[#706760]">
                        {inv.admission_number}
                      </span>
                      <span className="rounded bg-[#F7F4F0] px-1.5 py-0.5 text-[10px] font-semibold capitalize text-[#5C534C]">
                        {inv.boarding_status}
                      </span>
                      <span
                        className={`rounded border px-2 py-0.5 text-[10px] font-semibold uppercase ${invoiceBadge(
                          inv.status,
                        )}`}
                      >
                        {inv.status}
                      </span>
                    </div>

                    <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-[#5C534C]">
                      <span>Tuition/Core: KES {inv.tuition_and_core_amount.toLocaleString()}</span>
                      {inv.boarding_amount > 0 && (
                        <span>Boarding: KES {inv.boarding_amount.toLocaleString()}</span>
                      )}
                      {inv.transport_amount > 0 && (
                        <span className="font-medium text-[#C2410C]">
                          Transport: KES {inv.transport_amount.toLocaleString()}
                        </span>
                      )}
                      <span>
                        Due:{' '}
                        <strong className="font-mono">
                          {inv.extended_due_date ?? inv.due_date ?? '—'}
                        </strong>
                        {inv.extended_due_date && (
                          <span className="ml-1 text-[11px] text-violet-700">
                            (Extended grace period)
                          </span>
                        )}
                      </span>
                    </div>

                    {inv.installments.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        {inv.installments.map((inst) => (
                          <span
                            key={inst.id}
                            className="rounded-md border border-[#E6DFD6] bg-white px-2 py-0.5 text-[10px] text-[#4A423C]"
                          >
                            #{inst.installment_number} {inst.label}:{' '}
                            <strong className="font-mono">
                              {inst.amount_paid.toLocaleString()}/{inst.amount_due.toLocaleString()}
                            </strong>{' '}
                            ({inst.due_date})
                          </span>
                        ))}
                      </div>
                    )}
                  </div>

                  <div className="flex flex-col items-end gap-2">
                    <div className="text-right">
                      <p className="font-mono text-base font-bold text-[#1A1614]">
                        Bal: KES {inv.balance.toLocaleString()}
                      </p>
                      <p className="font-mono text-[11px] text-[#706760]">
                        Paid {inv.total_paid.toLocaleString()} / {inv.total_billed.toLocaleString()}
                      </p>
                    </div>

                    <div className="flex flex-wrap justify-end gap-1.5">
                      {inv.balance > 0 && (
                        <button
                          type="button"
                          onClick={() => openPayModal(inv)}
                          className="sk-btn-primary !px-2.5 !py-1 !text-[11px]"
                        >
                          <Smartphone className="size-3" />
                          Pay Now
                        </button>
                      )}
                      {isBursarOrAdmin && (
                        <>
                          <button
                            type="button"
                            onClick={() => openInstallmentsModal(inv)}
                            className="sk-btn-secondary !px-2.5 !py-1 !text-[11px]"
                          >
                            Installments
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setExtInvoice(inv)
                              setExtDate(inv.extended_due_date ?? inv.due_date ?? '')
                              setExtReason(inv.extension_reason ?? '')
                            }}
                            className="sk-btn-secondary !px-2.5 !py-1 !text-[11px]"
                          >
                            <CalendarClock className="size-3 text-violet-700" />
                            Extend
                          </button>
                        </>
                      )}
                      <button
                        type="button"
                        onClick={() => void openStudentStatement(inv.student_id)}
                        className="sk-btn-secondary !px-2.5 !py-1 !text-[11px]"
                      >
                        Statement
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* TAB 2: PAYMENTS & RECONCILIATION */}
      {tab === 'payments' && (
        <div className="no-print space-y-4">
          {isBursarOrAdmin && (
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs text-[#706760]">
                All M-Pesa (Paybill/Till), Bank Transfers, Visa Card charges, and Cash receipts.
              </p>
              <button
                type="button"
                onClick={() => setShowC2bSim((v) => !v)}
                className="sk-btn-secondary !text-xs"
              >
                <Smartphone className="size-3.5 text-[#EA580C]" />
                {showC2bSim ? 'Close C2B Simulator' : 'Simulate Inbound M-Pesa C2B'}
              </button>
            </div>
          )}

          {isBursarOrAdmin && showC2bSim && (
            <form onSubmit={handleSimulateC2b} className="sk-card space-y-3 p-4">
              <h3 className="text-xs font-bold text-[#1A1614]">
                Simulate Safaricom Daraja C2B Confirmation Callback
              </h3>
              <p className="text-[11px] text-[#706760]">
                Enter an Admission Number as BillRefNumber to auto-credit, or an unknown reference
                to test Unmatched Reconciliation.
              </p>
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-4">
                <input
                  required
                  value={c2bRef}
                  onChange={(e) => setC2bRef(e.target.value)}
                  placeholder="BillRefNumber (e.g. GHA-2026-0001)"
                  className="sk-input font-mono text-xs"
                />
                <input
                  required
                  type="number"
                  min={1}
                  value={c2bAmount}
                  onChange={(e) => setC2bAmount(e.target.value)}
                  placeholder="Amount (KES)"
                  className="sk-input font-mono text-xs"
                />
                <input
                  value={c2bPhone}
                  onChange={(e) => setC2bPhone(e.target.value)}
                  placeholder="MSISDN (2547...)"
                  className="sk-input font-mono text-xs"
                />
                <input
                  value={c2bPayer}
                  onChange={(e) => setC2bPayer(e.target.value)}
                  placeholder="Payer FirstName"
                  className="sk-input text-xs"
                />
              </div>
              <div className="flex justify-end">
                <button type="submit" disabled={simulatingC2b} className="sk-btn-primary !text-xs">
                  {simulatingC2b ? 'Dispatching...' : 'Send C2B Webhook'}
                </button>
              </div>
            </form>
          )}

          <div className="sk-card overflow-hidden">
            {payments.length === 0 ? (
              <div className="p-8 text-center text-sm text-[#706760]">
                No fee payments recorded yet.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-[#EBE5DD] bg-[#FAF8F5] text-[11px] uppercase tracking-wider text-[#706760]">
                    <tr>
                      <th className="px-4 py-3 font-semibold">Receipt &amp; Ref</th>
                      <th className="px-4 py-3 font-semibold">Learner / Account</th>
                      <th className="px-4 py-3 font-semibold">Channel</th>
                      <th className="px-4 py-3 font-semibold">Status</th>
                      <th className="px-4 py-3 text-right font-semibold">Amount</th>
                      {isBursarOrAdmin && <th className="px-4 py-3 text-right font-semibold" />}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#F2ECE5]">
                    {payments.map((p) => (
                      <tr key={p.id} className="hover:bg-[#FAF8F5]/60">
                        <td className="px-4 py-3">
                          <p className="font-mono font-bold text-[#1A1614]">{p.receipt_number}</p>
                          <p className="font-mono text-[11px] text-[#706760]">
                            {p.external_reference ?? '—'}
                          </p>
                        </td>
                        <td className="px-4 py-3">
                          <p className="font-semibold text-[#1A1614]">
                            {p.student_name ?? 'Unmatched Deposit'}
                          </p>
                          <p className="text-[11px] text-[#706760]">
                            Ref: {p.account_reference ?? '—'}
                            {p.payer_name ? ` · ${p.payer_name}` : ''}
                          </p>
                        </td>
                        <td className="px-4 py-3 capitalize text-[#4A423C]">
                          {p.channel.replace(/_/g, ' ')}
                        </td>
                        <td className="px-4 py-3">
                          <span
                            className={`rounded border px-2 py-0.5 text-[10px] font-semibold uppercase ${
                              p.status === 'completed'
                                ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                                : p.status === 'unmatched'
                                  ? 'border-amber-200 bg-amber-50 text-amber-800'
                                  : 'border-stone-200 bg-stone-100 text-[#5C534C]'
                            }`}
                          >
                            {p.status}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-right font-mono font-bold text-emerald-700">
                          KES {p.amount.toLocaleString()}
                        </td>
                        {isBursarOrAdmin && (
                          <td className="px-4 py-3 text-right">
                            {p.status === 'unmatched' && (
                              <button
                                type="button"
                                onClick={() => setReconcilePayment(p)}
                                className="sk-btn-primary !px-2.5 !py-1 !text-[11px]"
                              >
                                Reconcile
                              </button>
                            )}
                          </td>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 3: FEE STRUCTURES */}
      {isBursarOrAdmin && tab === 'structures' && (
        <div className="no-print space-y-4">
          <div className="flex justify-end">
            <button
              type="button"
              onClick={() => setShowNewStructure((v) => !v)}
              className="sk-btn-primary !text-xs"
            >
              <Plus className="size-3.5" />
              {showNewStructure ? 'Close Form' : 'New Fee Structure'}
            </button>
          </div>

          {showNewStructure && (
            <form onSubmit={handleCreateStructure} className="sk-card space-y-3 p-5">
              <h2 className="text-sm font-bold text-[#1A1614]">
                Create Vote-Head Fee Structure
              </h2>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
                <input
                  required
                  value={fsName}
                  onChange={(e) => setFsName(e.target.value)}
                  placeholder="e.g. Term 1 Boarding Fees"
                  className="sk-input text-xs sm:col-span-2"
                />
                <select
                  value={fsGradeId}
                  onChange={(e) => setFsGradeId(e.target.value)}
                  className="sk-input text-xs"
                >
                  <option value="">All Grades / Forms</option>
                  {grades.map((g) => (
                    <option key={g.id} value={g.id}>
                      {g.name}
                    </option>
                  ))}
                </select>
                <select
                  value={fsBoarding}
                  onChange={(e) => setFsBoarding(e.target.value as 'all' | 'day' | 'boarding')}
                  className="sk-input text-xs"
                >
                  <option value="all">All (Day &amp; Boarding)</option>
                  <option value="day">Day Scholars Only</option>
                  <option value="boarding">Boarders Only</option>
                </select>
              </div>
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-[#5C534C]">Vote-Head Breakdown</span>
                  <button
                    type="button"
                    onClick={() =>
                      setFsItems((prev) => [
                        ...prev,
                        { vote_head: '', amount: 0, category: 'boarding' },
                      ])
                    }
                    className="text-xs font-semibold text-[#EA580C] hover:underline"
                  >
                    + Add Vote Head
                  </button>
                </div>
                {fsItems.map((item, idx) => (
                  <div key={idx} className="grid grid-cols-1 gap-2 sm:grid-cols-12">
                    <input
                      required
                      value={item.vote_head}
                      onChange={(e) => {
                        const next = [...fsItems]
                        next[idx] = { ...next[idx], vote_head: e.target.value }
                        setFsItems(next)
                      }}
                      placeholder="Vote-head name (e.g. Boarding & Meals)"
                      className="sk-input text-xs sm:col-span-5"
                    />
                    <select
                      value={item.category}
                      onChange={(e) => {
                        const next = [...fsItems]
                        next[idx] = { ...next[idx], category: e.target.value }
                        setFsItems(next)
                      }}
                      className="sk-input text-xs sm:col-span-3"
                    >
                      <option value="tuition">Tuition</option>
                      <option value="boarding">Boarding</option>
                      <option value="exam">Exams</option>
                      <option value="activity">Activity / Co-Curricular</option>
                      <option value="other">Other</option>
                    </select>
                    <input
                      type="number"
                      min={0}
                      value={item.amount}
                      onChange={(e) => {
                        const next = [...fsItems]
                        next[idx] = { ...next[idx], amount: Number(e.target.value) }
                        setFsItems(next)
                      }}
                      className="sk-input font-mono text-xs sm:col-span-3"
                    />
                    <button
                      type="button"
                      onClick={() => setFsItems((prev) => prev.filter((_, i) => i !== idx))}
                      className="rounded p-1.5 text-[#9A9087] hover:text-red-600 sm:col-span-1"
                    >
                      <Trash2 className="size-3.5" />
                    </button>
                  </div>
                ))}
              </div>
              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#EBE5DD] pt-3">
                <div className="flex items-center gap-3 text-xs">
                  <label className="text-[#5C534C]">Due Date:</label>
                  <input
                    type="date"
                    value={fsDueDate}
                    onChange={(e) => setFsDueDate(e.target.value)}
                    className="sk-input !py-1 text-xs"
                  />
                  <span className="font-mono font-bold text-[#1A1614]">
                    Total: KES {fsItems.reduce((a, b) => a + b.amount, 0).toLocaleString()}
                  </span>
                </div>
                <button type="submit" disabled={savingStructure} className="sk-btn-primary !text-xs">
                  {savingStructure ? 'Saving...' : 'Save Fee Structure'}
                </button>
              </div>
            </form>
          )}

          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {structures.map((fs) => (
              <div key={fs.id} className="sk-card space-y-2.5 p-4">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-bold text-[#1A1614]">{fs.name}</h3>
                    <p className="text-xs text-[#706760]">
                      {fs.term_name} · {fs.grade_name ?? 'All Grades'} ·{' '}
                      <span className="capitalize">{fs.boarding_status}</span>
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-sm font-bold text-[#C2410C]">
                      KES {fs.total_amount.toLocaleString()}
                    </span>
                    <button
                      type="button"
                      onClick={() => void handleDeleteStructure(fs.id)}
                      className="rounded p-1 text-[#9A9087] hover:text-red-600"
                    >
                      <Trash2 className="size-3.5" />
                    </button>
                  </div>
                </div>
                <div className="space-y-1 border-t border-[#F2ECE5] pt-2 text-xs">
                  {fs.items.map((it, idx) => (
                    <div key={idx} className="flex justify-between text-[#4A423C]">
                      <span>{it.vote_head}</span>
                      <span className="font-mono">KES {it.amount.toLocaleString()}</span>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 3B: DUAL-CONTROL WAIVERS & REVERSALS (PRINCIPAL APPROVAL) */}
      {isBursarOrAdmin && tab === 'approvals' && (
        <div className="no-print space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-xs text-[#5C534C]">
              Fee waivers and payment reversals submitted by the Bursar require{' '}
              <strong>Principal approval</strong> before learner balances are modified.
            </p>
            <button
              type="button"
              onClick={() => setShowAdjForm((v) => !v)}
              className="sk-btn-primary !text-xs"
            >
              <Plus className="size-3.5" />
              Request Waiver / Reversal
            </button>
          </div>

          {showAdjForm && (
            <form onSubmit={handleSubmitAdjustment} className="sk-card space-y-3 p-4">
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                <select
                  value={adjType}
                  onChange={(e) => setAdjType(e.target.value as FeeAdjustmentType)}
                  className="sk-input text-xs"
                >
                  <option value="waiver">Fee Waiver / Bursary Discount</option>
                  <option value="reversal">Payment Reversal</option>
                </select>
                <select
                  required
                  value={adjStudentId}
                  onChange={(e) => {
                    setAdjStudentId(e.target.value)
                    setAdjInvoiceId('')
                    setAdjPaymentId('')
                  }}
                  className="sk-input text-xs"
                >
                  <option value="">Select learner...</option>
                  {students.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.admission_number} · {s.full_name}
                    </option>
                  ))}
                </select>
                {adjType === 'waiver' ? (
                  <select
                    required
                    value={adjInvoiceId}
                    onChange={(e) => setAdjInvoiceId(e.target.value)}
                    className="sk-input text-xs"
                  >
                    <option value="">Select invoice...</option>
                    {invoices
                      .filter((i) => !adjStudentId || i.student_id === adjStudentId)
                      .map((i) => (
                        <option key={i.id} value={i.id}>
                          {i.invoice_number} (Bal: KES {i.balance.toLocaleString()})
                        </option>
                      ))}
                  </select>
                ) : (
                  <select
                    required
                    value={adjPaymentId}
                    onChange={(e) => {
                      setAdjPaymentId(e.target.value)
                      const found = payments.find((p) => p.id === e.target.value)
                      if (found) setAdjAmount(String(found.amount))
                    }}
                    className="sk-input text-xs"
                  >
                    <option value="">Select completed payment...</option>
                    {payments
                      .filter(
                        (p) =>
                          p.status === 'completed' &&
                          (!adjStudentId || p.student_id === adjStudentId),
                      )
                      .map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.receipt_number} · KES {p.amount.toLocaleString()}
                        </option>
                      ))}
                  </select>
                )}
              </div>
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                <input
                  required
                  type="number"
                  min={1}
                  value={adjAmount}
                  onChange={(e) => setAdjAmount(e.target.value)}
                  placeholder="Amount (KES)"
                  className="sk-input tabular-nums text-xs"
                />
                <input
                  required
                  minLength={5}
                  value={adjReason}
                  onChange={(e) => setAdjReason(e.target.value)}
                  placeholder="Justification (e.g. Bursary letter ref or duplicate bank slip)"
                  className="sk-input text-xs sm:col-span-2"
                />
              </div>
              <div className="flex justify-end">
                <button type="submit" disabled={savingAdj} className="sk-btn-primary !text-xs">
                  {savingAdj ? 'Submitting...' : 'Send to Principal for Approval'}
                </button>
              </div>
            </form>
          )}

          <div className="sk-card overflow-x-auto">
            {adjustments.length === 0 ? (
              <div className="p-8 text-center text-sm text-[#706760]">
                No waiver or reversal requests recorded.
              </div>
            ) : (
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#EBE5DD] bg-[#FAF8F5] text-[11px] uppercase text-[#706760]">
                  <tr>
                    <th className="px-4 py-2.5">Type</th>
                    <th className="px-4 py-2.5">Learner</th>
                    <th className="px-4 py-2.5">Reference</th>
                    <th className="px-4 py-2.5 text-right">Amount</th>
                    <th className="px-4 py-2.5">Reason</th>
                    <th className="px-4 py-2.5">Status</th>
                    <th className="px-4 py-2.5 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F2ECE5]">
                  {adjustments.map((adj) => (
                    <tr key={adj.id}>
                      <td className="px-4 py-2.5 font-semibold capitalize text-[#1A1614]">
                        {adj.request_type}
                      </td>
                      <td className="px-4 py-2.5">
                        <div className="font-medium text-[#1A1614]">{adj.student_name}</div>
                        <div className="tabular-nums text-[11px] text-[#706760]">
                          {adj.admission_number}
                        </div>
                      </td>
                      <td className="px-4 py-2.5 tabular-nums text-[#5C534C]">
                        {adj.receipt_number ?? adj.invoice_number ?? '—'}
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums font-semibold text-[#1A1614]">
                        KES {adj.amount.toLocaleString()}
                      </td>
                      <td className="px-4 py-2.5 text-[#5C534C]">
                        <div>{adj.reason}</div>
                        {adj.review_notes && (
                          <div className="text-[11px] text-emerald-700">
                            Principal: {adj.review_notes}
                          </div>
                        )}
                      </td>
                      <td className="px-4 py-2.5 capitalize">{adj.status}</td>
                      <td className="px-4 py-2.5 text-right">
                        {adj.status === 'pending' && isPrincipal ? (
                          <div className="inline-flex gap-1.5">
                            <button
                              type="button"
                              onClick={() => void handleReviewAdjustment(adj.id, 'approved')}
                              className="sk-btn-primary !px-2.5 !py-1 !text-[11px]"
                            >
                              Approve
                            </button>
                            <button
                              type="button"
                              onClick={() => void handleReviewAdjustment(adj.id, 'rejected')}
                              className="sk-btn-secondary !px-2.5 !py-1 !text-[11px]"
                            >
                              Reject
                            </button>
                          </div>
                        ) : (
                          <span className="text-[11px] text-[#8A7F76]">
                            {adj.reviewed_by_name ? `By ${adj.reviewed_by_name}` : 'Awaiting Principal'}
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>
      )}

      {/* TAB 4: PER-SCHOOL M-PESA / BANK / VISA CONFIG */}
      {isBursarOrAdmin && tab === 'config' && (
        <form onSubmit={handleSaveConfig} className="no-print space-y-4">
          <div className="sk-card space-y-3 p-5">
            <div className="flex items-center gap-2">
              <Smartphone className="size-4 text-[#EA580C]" />
              <h2 className="text-sm font-bold text-[#1A1614]">
                Per-School Safaricom M-Pesa Daraja (Paybill &amp; Buy Goods Till)
              </h2>
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-[#5C534C]">Mode</label>
                <select
                  value={cfgMpesaMode}
                  onChange={(e) => setCfgMpesaMode(e.target.value as MpesaMode)}
                  className="sk-input w-full text-xs"
                >
                  <option value="sandbox_mock">Sandbox Mock (Zero-Config Local Testing)</option>
                  <option value="daraja_sandbox">Safaricom Daraja Sandbox</option>
                  <option value="daraja_live">Safaricom Daraja Live</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                  Collection Channel
                </label>
                <select
                  value={cfgMpesaChannel}
                  onChange={(e) => setCfgMpesaChannel(e.target.value as MpesaChannelType)}
                  className="sk-input w-full text-xs"
                >
                  <option value="paybill">Paybill (CustomerPayBillOnline)</option>
                  <option value="till">Buy Goods Till (CustomerBuyGoodsOnline)</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                  Business Shortcode / Paybill
                </label>
                <input
                  value={cfgShortcode}
                  onChange={(e) => setCfgShortcode(e.target.value)}
                  placeholder="e.g. 522522 or 174379"
                  className="sk-input w-full font-mono text-xs"
                />
              </div>
              {cfgMpesaChannel === 'till' && (
                <div>
                  <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                    Buy Goods Till Number
                  </label>
                  <input
                    value={cfgTill}
                    onChange={(e) => setCfgTill(e.target.value)}
                    placeholder="e.g. 8459201"
                    className="sk-input w-full font-mono text-xs"
                  />
                </div>
              )}
              <div>
                <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                  Consumer Key {config?.has_mpesa_credentials ? '(Encrypted — leave blank to keep)' : ''}
                </label>
                <input
                  type="password"
                  value={cfgKey}
                  onChange={(e) => setCfgKey(e.target.value)}
                  placeholder="Daraja Consumer Key"
                  className="sk-input w-full font-mono text-xs"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                  Consumer Secret
                </label>
                <input
                  type="password"
                  value={cfgSecret}
                  onChange={(e) => setCfgSecret(e.target.value)}
                  placeholder="Daraja Consumer Secret"
                  className="sk-input w-full font-mono text-xs"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                  Lipa na M-Pesa Passkey
                </label>
                <input
                  type="password"
                  value={cfgPasskey}
                  onChange={(e) => setCfgPasskey(e.target.value)}
                  placeholder="Daraja Passkey"
                  className="sk-input w-full font-mono text-xs"
                />
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="sk-card space-y-3 p-5">
              <div className="flex items-center gap-2">
                <Landmark className="size-4 text-[#EA580C]" />
                <h2 className="text-sm font-bold text-[#1A1614]">Bank Transfer Details</h2>
              </div>
              <input
                value={cfgBankName}
                onChange={(e) => setCfgBankName(e.target.value)}
                placeholder="Bank Name (e.g. KCB / Equity / Co-op)"
                className="sk-input w-full text-xs"
              />
              <input
                value={cfgBankBranch}
                onChange={(e) => setCfgBankBranch(e.target.value)}
                placeholder="Branch"
                className="sk-input w-full text-xs"
              />
              <input
                value={cfgBankAccName}
                onChange={(e) => setCfgBankAccName(e.target.value)}
                placeholder="Account Name"
                className="sk-input w-full text-xs"
              />
              <div className="grid grid-cols-2 gap-2">
                <input
                  value={cfgBankAccNo}
                  onChange={(e) => setCfgBankAccNo(e.target.value)}
                  placeholder="Account Number"
                  className="sk-input font-mono text-xs"
                />
                <input
                  value={cfgBankSwift}
                  onChange={(e) => setCfgBankSwift(e.target.value)}
                  placeholder="Bank Paybill / SWIFT"
                  className="sk-input font-mono text-xs"
                />
              </div>
            </div>

            <div className="sk-card space-y-3 p-5">
              <div className="flex items-center gap-2">
                <Building2 className="size-4 text-[#EA580C]" />
                <h2 className="text-sm font-bold text-[#1A1614]">Visa / Card Gateway</h2>
              </div>
              <label className="inline-flex items-center gap-2 text-xs text-[#5C534C]">
                <input
                  type="checkbox"
                  checked={cfgVisaEnabled}
                  onChange={(e) => setCfgVisaEnabled(e.target.checked)}
                  className="accent-[#EA580C]"
                />
                Enable Visa Card Fee Payments
              </label>
              <input
                value={cfgVisaMerchant}
                onChange={(e) => setCfgVisaMerchant(e.target.value)}
                placeholder="Visa Merchant ID"
                className="sk-input w-full font-mono text-xs"
              />
              <input
                type="password"
                value={cfgVisaKey}
                onChange={(e) => setCfgVisaKey(e.target.value)}
                placeholder={
                  config?.has_visa_credentials
                    ? 'Visa API Key (Encrypted — leave blank to keep)'
                    : 'Visa Gateway API Key (optional in sandbox)'
                }
                className="sk-input w-full font-mono text-xs"
              />
              <div className="pt-2 text-right">
                <button type="submit" disabled={savingConfig} className="sk-btn-primary !text-xs">
                  {savingConfig ? 'Encrypting & Saving...' : 'Save Payment Channels'}
                </button>
              </div>
            </div>
          </div>
        </form>
      )}

      {/* MULTI-CHANNEL PAYMENT MODAL */}
      {payInvoice && (
        <div
          className="no-print fixed inset-0 z-50 flex items-center justify-center bg-[#1A1614]/45 p-4 backdrop-blur-[1px]"
          role="dialog"
          aria-modal="true"
        >
          <form
            onSubmit={handleSubmitPayment}
            className="w-full max-w-md space-y-4 rounded-xl border border-[#DFD8CE] bg-white p-6 shadow-2xl"
          >
            <div className="flex items-start justify-between border-b border-[#EBE5DD] pb-3">
              <div>
                <p className="font-mono text-[11px] font-semibold text-[#C2410C]">
                  {payInvoice.invoice_number}
                </p>
                <h2 className="text-base font-bold text-[#1A1614]">{payInvoice.student_name}</h2>
                <p className="text-xs text-[#706760]">
                  Current Balance: KES {payInvoice.balance.toLocaleString()}
                </p>
              </div>
              <button type="button" onClick={() => setPayInvoice(null)}>
                <X className="size-4 text-[#706760]" />
              </button>
            </div>

            <div className="grid grid-cols-2 gap-1.5">
              {(
                [
                  { id: 'mpesa_stk', label: 'M-Pesa STK Push' },
                  { id: 'visa', label: 'Visa Card' },
                  ...(isBursarOrAdmin
                    ? [
                        { id: 'bank_transfer' as const, label: 'Bank Transfer' },
                        { id: 'cash' as const, label: 'Cash Receipt' },
                      ]
                    : []),
                ] as const
              ).map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setPayMethod(m.id)}
                  className={`rounded-lg border px-3 py-2 text-xs font-semibold ${
                    payMethod === m.id
                      ? 'border-[#EA580C] bg-[#FFF4EC] text-[#C2410C]'
                      : 'border-[#E6DFD6] text-[#5C534C]'
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>

            <div className="space-y-2.5">
              <div>
                <label className="mb-1 block text-xs font-medium text-[#5C534C]">Amount (KES)</label>
                <input
                  required
                  type="number"
                  min={1}
                  value={payAmount}
                  onChange={(e) => setPayAmount(e.target.value)}
                  className="sk-input w-full font-mono text-sm font-bold"
                />
              </div>

              {payMethod === 'mpesa_stk' && (
                <div>
                  <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                    M-Pesa Phone Number (07xx / 2547xx)
                  </label>
                  <input
                    required
                    value={payPhone}
                    onChange={(e) => setPayPhone(e.target.value)}
                    className="sk-input w-full font-mono text-xs"
                  />
                </div>
              )}

              {payMethod === 'visa' && (
                <div className="grid grid-cols-2 gap-2">
                  <input
                    required
                    value={payPayerName}
                    onChange={(e) => setPayPayerName(e.target.value)}
                    placeholder="Cardholder Name"
                    className="sk-input text-xs"
                  />
                  <input
                    required
                    value={payCardLast4}
                    onChange={(e) => setPayCardLast4(e.target.value)}
                    placeholder="Card Last 4 (e.g. 4242)"
                    className="sk-input font-mono text-xs"
                  />
                </div>
              )}

              {payMethod === 'bank_transfer' && (
                <div className="grid grid-cols-2 gap-2">
                  <input
                    required
                    value={payBankName}
                    onChange={(e) => setPayBankName(e.target.value)}
                    placeholder="Bank Name"
                    className="sk-input text-xs"
                  />
                  <input
                    required
                    value={payRef}
                    onChange={(e) => setPayRef(e.target.value)}
                    placeholder="Slip / EFT Ref #"
                    className="sk-input font-mono text-xs uppercase"
                  />
                </div>
              )}

              {payMethod === 'cash' && (
                <input
                  value={payPayerName}
                  onChange={(e) => setPayPayerName(e.target.value)}
                  placeholder="Received From (Parent / Guardian Name)"
                  className="sk-input w-full text-xs"
                />
              )}
            </div>

            <div className="flex justify-end gap-2 border-t border-[#EBE5DD] pt-3">
              <button
                type="button"
                onClick={() => setPayInvoice(null)}
                className="sk-btn-secondary !text-xs"
              >
                Cancel
              </button>
              <button type="submit" disabled={submittingPayment} className="sk-btn-primary !text-xs">
                {submittingPayment ? 'Processing...' : 'Confirm Payment'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* INSTALLMENT PLAN MODAL */}
      {instInvoice && (
        <div
          className="no-print fixed inset-0 z-50 flex items-center justify-center bg-[#1A1614]/45 p-4 backdrop-blur-[1px]"
          role="dialog"
          aria-modal="true"
        >
          <form
            onSubmit={handleSaveInstallments}
            className="w-full max-w-lg space-y-4 rounded-xl border border-[#DFD8CE] bg-white p-6 shadow-2xl"
          >
            <div className="flex items-start justify-between border-b border-[#EBE5DD] pb-3">
              <div>
                <h2 className="text-base font-bold text-[#1A1614]">
                  Installment Schedule — {instInvoice.student_name}
                </h2>
                <p className="text-xs text-[#706760]">
                  Total Billed: KES {instInvoice.total_billed.toLocaleString()}
                </p>
              </div>
              <button type="button" onClick={() => setInstInvoice(null)}>
                <X className="size-4 text-[#706760]" />
              </button>
            </div>
            <div className="space-y-2">
              {instRows.map((row, idx) => (
                <div key={idx} className="grid grid-cols-12 gap-2">
                  <input
                    required
                    value={row.label}
                    onChange={(e) => {
                      const next = [...instRows]
                      next[idx] = { ...next[idx], label: e.target.value }
                      setInstRows(next)
                    }}
                    className="sk-input col-span-5 text-xs"
                  />
                  <input
                    required
                    type="number"
                    min={1}
                    value={row.amount_due}
                    onChange={(e) => {
                      const next = [...instRows]
                      next[idx] = { ...next[idx], amount_due: e.target.value }
                      setInstRows(next)
                    }}
                    className="sk-input col-span-3 font-mono text-xs"
                  />
                  <input
                    required
                    type="date"
                    value={row.due_date}
                    onChange={(e) => {
                      const next = [...instRows]
                      next[idx] = { ...next[idx], due_date: e.target.value }
                      setInstRows(next)
                    }}
                    className="sk-input col-span-4 text-xs"
                  />
                </div>
              ))}
            </div>
            <div className="flex justify-end gap-2 border-t border-[#EBE5DD] pt-3">
              <button
                type="button"
                onClick={() => setInstInvoice(null)}
                className="sk-btn-secondary !text-xs"
              >
                Cancel
              </button>
              <button type="submit" disabled={savingInstallments} className="sk-btn-primary !text-xs">
                {savingInstallments ? 'Saving...' : 'Save Installment Plan'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* EXTENDED PAYMENT PERIOD MODAL */}
      {extInvoice && (
        <div
          className="no-print fixed inset-0 z-50 flex items-center justify-center bg-[#1A1614]/45 p-4 backdrop-blur-[1px]"
          role="dialog"
          aria-modal="true"
        >
          <form
            onSubmit={handleSaveExtension}
            className="w-full max-w-md space-y-4 rounded-xl border border-[#DFD8CE] bg-white p-6 shadow-2xl"
          >
            <div className="flex items-start justify-between border-b border-[#EBE5DD] pb-3">
              <div>
                <h2 className="text-base font-bold text-[#1A1614]">
                  Approve Extended Payment Period
                </h2>
                <p className="text-xs text-[#706760]">
                  {extInvoice.student_name} · Balance KES {extInvoice.balance.toLocaleString()}
                </p>
              </div>
              <button type="button" onClick={() => setExtInvoice(null)}>
                <X className="size-4 text-[#706760]" />
              </button>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                Extended Grace Due Date *
              </label>
              <input
                required
                type="date"
                value={extDate}
                onChange={(e) => setExtDate(e.target.value)}
                className="sk-input w-full text-xs"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                Bursar Approval Reason *
              </label>
              <textarea
                required
                rows={2}
                minLength={3}
                value={extReason}
                onChange={(e) => setExtReason(e.target.value)}
                placeholder="e.g. Parent committed to clear balance after salary date"
                className="sk-input w-full text-xs"
              />
            </div>
            <label className="inline-flex items-center gap-2 text-xs text-[#5C534C]">
              <input
                type="checkbox"
                checked={extNotify}
                onChange={(e) => setExtNotify(e.target.checked)}
                className="accent-[#EA580C]"
              />
              Send WhatsApp &amp; In-App extension confirmation to parent
            </label>
            <div className="flex justify-end gap-2 border-t border-[#EBE5DD] pt-3">
              <button
                type="button"
                onClick={() => setExtInvoice(null)}
                className="sk-btn-secondary !text-xs"
              >
                Cancel
              </button>
              <button type="submit" disabled={savingExtension} className="sk-btn-primary !text-xs">
                {savingExtension ? 'Approving...' : 'Approve Grace Extension'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* RECONCILE UNMATCHED PAYMENT MODAL */}
      {reconcilePayment && (
        <div
          className="no-print fixed inset-0 z-50 flex items-center justify-center bg-[#1A1614]/45 p-4 backdrop-blur-[1px]"
          role="dialog"
          aria-modal="true"
        >
          <form
            onSubmit={handleReconcileSubmit}
            className="w-full max-w-md space-y-4 rounded-xl border border-[#DFD8CE] bg-white p-6 shadow-2xl"
          >
            <h2 className="text-base font-bold text-[#1A1614]">Reconcile Unmatched Deposit</h2>
            <p className="text-xs text-[#5C534C]">
              Receipt <strong>{reconcilePayment.receipt_number}</strong> · Ref{' '}
              <strong className="font-mono">{reconcilePayment.external_reference}</strong> · KES{' '}
              <strong>{reconcilePayment.amount.toLocaleString()}</strong>
            </p>
            <select
              required
              value={reconcileStudentId}
              onChange={(e) => setReconcileStudentId(e.target.value)}
              className="sk-input w-full text-xs"
            >
              <option value="">Select learner to credit...</option>
              {students.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.admission_number} · {s.full_name}
                </option>
              ))}
            </select>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setReconcilePayment(null)}
                className="sk-btn-secondary !text-xs"
              >
                Cancel
              </button>
              <button type="submit" className="sk-btn-primary !text-xs">
                Credit Learner Ledger
              </button>
            </div>
          </form>
        </div>
      )}

      {/* PRINTABLE STUDENT FINANCIAL STATEMENT MODAL */}
      {statement && (
        <div
          className="fixed inset-0 z-50 flex flex-col bg-[#1A1614]/55 p-0 backdrop-blur-[2px] sm:p-5 print:static print:block print:bg-white print:p-0"
          role="dialog"
          aria-modal="true"
        >
          <div className="no-print mx-auto flex w-full max-w-3xl items-center justify-between rounded-t-xl border border-[#DFD8CE] bg-[#FAF8F5] px-4 py-3">
            <span className="text-xs font-bold text-[#1A1614]">
              Fee Statement — {statement.student_name}
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => window.print()}
                className="sk-btn-primary !py-1.5 !text-xs"
              >
                <Printer className="size-3.5" />
                Print Statement
              </button>
              <button type="button" onClick={() => setStatement(null)}>
                <X className="size-4 text-[#706760]" />
              </button>
            </div>
          </div>
          <div className="mx-auto max-h-[82vh] w-full max-w-3xl overflow-y-auto bg-white p-6 sm:rounded-b-xl print:max-h-none print:max-w-none print:overflow-visible">
            <div className="border-b-2 border-[#1A1614] pb-3">
              <h2 className="text-lg font-extrabold uppercase text-[#1A1614]">
                {activeMembership?.school_name} — Official Fee Statement
              </h2>
              <p className="mt-1 text-xs text-[#4A423C]">
                Learner: <strong>{statement.student_name}</strong> · Adm No:{' '}
                <strong className="font-mono">{statement.admission_number}</strong> ·{' '}
                <span className="capitalize">{statement.boarding_status}</span>
              </p>
            </div>
            <div className="mt-4 grid grid-cols-3 gap-3 text-center text-xs">
              <div className="rounded border border-[#EBE5DD] p-2.5">
                <p className="text-[#706760]">Total Billed</p>
                <p className="font-mono text-sm font-bold">
                  KES {statement.total_billed.toLocaleString()}
                </p>
              </div>
              <div className="rounded border border-[#EBE5DD] p-2.5">
                <p className="text-[#706760]">Total Paid</p>
                <p className="font-mono text-sm font-bold text-emerald-700">
                  KES {statement.total_paid.toLocaleString()}
                </p>
              </div>
              <div className="rounded border border-[#EBE5DD] bg-[#FFF4EC] p-2.5">
                <p className="text-[#C2410C]">Closing Balance</p>
                <p className="font-mono text-sm font-bold text-[#C2410C]">
                  KES {statement.total_balance.toLocaleString()}
                </p>
              </div>
            </div>

            <table className="mt-5 w-full border-collapse border border-[#DFD8CE] text-left text-xs">
              <thead>
                <tr className="bg-[#FAF8F5]">
                  <th className="border border-[#DFD8CE] px-2.5 py-2">Date</th>
                  <th className="border border-[#DFD8CE] px-2.5 py-2">Description</th>
                  <th className="border border-[#DFD8CE] px-2.5 py-2 text-right">Debit</th>
                  <th className="border border-[#DFD8CE] px-2.5 py-2 text-right">Credit</th>
                  <th className="border border-[#DFD8CE] px-2.5 py-2 text-right">Balance</th>
                </tr>
              </thead>
              <tbody>
                {statement.ledger.map((e) => (
                  <tr key={e.id}>
                    <td className="border border-[#DFD8CE] px-2.5 py-1.5 font-mono">
                      {e.occurred_at.slice(0, 10)}
                    </td>
                    <td className="border border-[#DFD8CE] px-2.5 py-1.5">{e.description}</td>
                    <td className="border border-[#DFD8CE] px-2.5 py-1.5 text-right font-mono">
                      {e.debit_amount > 0 ? e.debit_amount.toLocaleString() : '—'}
                    </td>
                    <td className="border border-[#DFD8CE] px-2.5 py-1.5 text-right font-mono text-emerald-700">
                      {e.credit_amount > 0 ? e.credit_amount.toLocaleString() : '—'}
                    </td>
                    <td className="border border-[#DFD8CE] px-2.5 py-1.5 text-right font-mono font-semibold">
                      {e.running_balance.toLocaleString()}
                    </td>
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
