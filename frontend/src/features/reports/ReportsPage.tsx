import {
  Award,
  Briefcase,
  CheckCircle2,
  ClipboardCheck,
  CreditCard,
  Download,
  FileSpreadsheet,
  FileText,
  ShieldAlert,
  Users,
  UtensilsCrossed,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'

import { useAuth } from '../../app/AuthContext'
import { apiRequest, getAccessToken } from '../../lib/api'
import type { AcademicYearOut } from '../../lib/types'

interface ReportCardDef {
  domain: string
  title: string
  subtitle: string
  icon: typeof Award
  usesTerm?: boolean
  allowed: (role: string | undefined, isSuper: boolean) => boolean
}

const REPORT_CARDS: ReportCardDef[] = [
  {
    domain: 'kemis',
    title: 'KEMIS Learner Registry',
    subtitle: 'UPI, Birth Certificate #, KNEC Assessment #, Boarding status & Guardian contacts.',
    icon: Users,
    allowed: (r, s) => s || r === 'school_admin' || r === 'principal' || r === 'senior_teacher',
  },
  {
    domain: 'knec',
    title: 'KNEC CBA / SBA Compliance',
    subtitle: 'Learning Area scores, EE1–BE2 performance levels, points & CBC core competencies.',
    icon: Award,
    usesTerm: true,
    allowed: (r, s) => s || r === 'school_admin' || r === 'principal' || r === 'senior_teacher',
  },
  {
    domain: 'attendance',
    title: 'Student Daily Attendance Register',
    subtitle: 'Full stream roll-call history (Present, Absent, Late, Excused) & remarks.',
    icon: ClipboardCheck,
    allowed: (r, s) => s || r === 'school_admin' || r === 'principal' || r === 'senior_teacher',
  },
  {
    domain: 'finance',
    title: 'Finance, Fee Balances & Arrears',
    subtitle: 'Unified invoices (Tuition, Boarding, Transport), collections, balances & extensions.',
    icon: CreditCard,
    usesTerm: true,
    allowed: (r, s) => s || r === 'school_admin' || r === 'principal' || r === 'bursar',
  },
  {
    domain: 'catering',
    title: 'Whole-School Food Budget & Stock',
    subtitle: 'Catering budgets vs procurement spend, store stock levels & low-stock flags.',
    icon: UtensilsCrossed,
    allowed: (r, s) =>
      s || r === 'school_admin' || r === 'principal' || r === 'bursar' || r === 'senior_teacher',
  },
  {
    domain: 'staff',
    title: 'Staff HR, TSC & Insurance Registry',
    subtitle: 'Teaching TSC numbers, job groups, non-teaching departments & medical insurance.',
    icon: Briefcase,
    allowed: (r, s) => s || r === 'school_admin' || r === 'principal' || r === 'senior_teacher',
  },
  {
    domain: 'discipline',
    title: 'Discipline, Suspensions & Expulsions',
    subtitle: 'Incident log, Principal approval trail, suspension effective dates & resolutions.',
    icon: ShieldAlert,
    allowed: (r, s) => s || r === 'school_admin' || r === 'principal' || r === 'senior_teacher',
  },
]

export function ReportsPage() {
  const { user, activeMembership, activeSchoolId } = useAuth()
  const [years, setYears] = useState<AcademicYearOut[]>([])
  const [selectedTermId, setSelectedTermId] = useState('')
  const [busyKey, setBusyKey] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const allTerms = useMemo(
    () => years.flatMap((y) => y.terms.map((t) => ({ ...t, year_name: y.name }))),
    [years],
  )

  const loadYears = useCallback(async () => {
    if (!activeSchoolId) return
    try {
      const data = await apiRequest<AcademicYearOut[]>('/api/v1/academics/years', {
        requireSchool: true,
      })
      setYears(data)
      const terms = data.flatMap((y) => y.terms)
      const curr = terms.find((t) => t.is_current) ?? terms[0]
      if (curr) setSelectedTermId(curr.id)
    } catch {
      // Optional term selector fallback
    }
  }, [activeSchoolId])

  useEffect(() => {
    void loadYears()
  }, [loadYears])

  const visibleCards = useMemo(
    () =>
      REPORT_CARDS.filter((c) => c.allowed(activeMembership?.role, Boolean(user?.is_platform_admin))),
    [activeMembership?.role, user?.is_platform_admin],
  )

  async function handleExport(domain: string, fmt: 'csv' | 'xlsx' | 'pdf') {
    if (!activeSchoolId) return
    const key = `${domain}-${fmt}`
    setBusyKey(key)
    setError(null)
    try {
      const qs = new URLSearchParams({ format: fmt })
      if (selectedTermId) qs.set('term_id', selectedTermId)
      const token = getAccessToken()
      const apiBase = import.meta.env.VITE_API_BASE_URL ?? ''
      const res = await fetch(`${apiBase}/api/v1/reports/export/${domain}?${qs}`, {
        credentials: 'include',
        headers: {
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
          'X-School-Id': activeSchoolId,
        },
      })
      if (!res.ok) {
        const msg = await res.text()
        throw new Error(msg || `Export failed (${res.status})`)
      }
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `smartskuli-${domain}.${fmt}`
      a.click()
      URL.revokeObjectURL(url)
      setNotice(`Downloaded ${domain.toUpperCase()} compliance report (${fmt.toUpperCase()}).`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Export failed')
    } finally {
      setBusyKey(null)
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[#EBE5DD] pb-5">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#C2410C]">
            Compliance &amp; Audit Exports
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-[#1A1614]">
            Reports &amp; Compliance Center
          </h1>
          <p className="mt-1 text-sm text-[#706760]">
            One-click CSV, Excel (.xlsx), and Landscape A4 PDF exports across Academics/KNEC, KEMIS,
            Attendance, Finance, Catering, Staff HR, and Discipline. Every export is logged in the
            audit trail.
          </p>
        </div>

        {allTerms.length > 0 && (
          <select
            value={selectedTermId}
            onChange={(e) => setSelectedTermId(e.target.value)}
            className="sk-input !py-1.5 text-xs font-medium"
            aria-label="Select Term for term-scoped reports"
          >
            {allTerms.map((t) => (
              <option key={t.id} value={t.id}>
                {t.year_name} · {t.name}
              </option>
            ))}
          </select>
        )}
      </div>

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

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {visibleCards.map((card) => {
          const Icon = card.icon
          return (
            <div key={card.domain} className="sk-card flex flex-col justify-between p-5">
              <div>
                <div className="flex items-center gap-2.5">
                  <span className="flex size-9 items-center justify-center rounded-lg bg-[#FFF4EC] text-[#EA580C]">
                    <Icon className="size-4" />
                  </span>
                  <div>
                    <h2 className="text-sm font-bold text-[#1A1614]">{card.title}</h2>
                    {card.usesTerm && (
                      <span className="text-[10px] font-semibold uppercase text-[#8A7F76]">
                        Filtered by selected term
                      </span>
                    )}
                  </div>
                </div>
                <p className="mt-2.5 text-xs leading-relaxed text-[#5C534C]">{card.subtitle}</p>
              </div>

              <div className="mt-4 flex flex-wrap gap-2 border-t border-[#F2ECE5] pt-3">
                <button
                  type="button"
                  disabled={busyKey !== null}
                  onClick={() => void handleExport(card.domain, 'csv')}
                  className="sk-btn-secondary !px-3 !py-1.5 !text-xs"
                >
                  <Download className="size-3.5 text-[#EA580C]" />
                  {busyKey === `${card.domain}-csv` ? '...' : 'CSV'}
                </button>
                <button
                  type="button"
                  disabled={busyKey !== null}
                  onClick={() => void handleExport(card.domain, 'xlsx')}
                  className="sk-btn-secondary !px-3 !py-1.5 !text-xs"
                >
                  <FileSpreadsheet className="size-3.5 text-emerald-700" />
                  {busyKey === `${card.domain}-xlsx` ? '...' : 'Excel (.xlsx)'}
                </button>
                <button
                  type="button"
                  disabled={busyKey !== null}
                  onClick={() => void handleExport(card.domain, 'pdf')}
                  className="sk-btn-primary !px-3 !py-1.5 !text-xs"
                >
                  <FileText className="size-3.5" />
                  {busyKey === `${card.domain}-pdf` ? '...' : 'PDF Report'}
                </button>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
