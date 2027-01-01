import {
  CheckCircle2,
  ExternalLink,
  Globe,
  History,
  Inbox,
  LayoutTemplate,
  Plus,
  Route as RouteIcon,
  ShieldCheck,
  Trash2,
} from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'

import { useAuth } from '../../app/AuthContext'
import { apiRequest } from '../../lib/api'
import type {
  AdmissionsInquiryOut,
  CustomPublicRoute,
  DataRetentionPolicyOut,
  InquiryStatus,
  SiteSettingsOut,
  SiteTemplateKey,
  SystemAuditLogOut,
} from '../../lib/types'

type TabKey = 'template' | 'routes' | 'inquiries' | 'retention' | 'audit'

const TEMPLATES: Array<{
  key: SiteTemplateKey
  name: string
  desc: string
  swatch: string
}> = [
  {
    key: 'modern_orange',
    name: 'Editorial Warmth',
    desc: 'Crisp white & warm stone canvas with burnt-orange highlights and clean typography.',
    swatch: 'from-[#EA580C] to-[#F97316]',
  },
  {
    key: 'classic_academy',
    name: 'Heritage Crest',
    desc: 'Deep navy & warm gold formal prospectus style suited to national & boarding schools.',
    swatch: 'from-[#1E293B] to-[#B45309]',
  },
  {
    key: 'cbc_vibrant',
    name: 'CBC Discovery',
    desc: 'Fresh emerald & terracotta competency-focused cards showcasing learning areas & clubs.',
    swatch: 'from-[#047857] to-[#EA580C]',
  },
]

export function SiteSettingsPage() {
  const { activeSchoolId } = useAuth()
  const [tab, setTab] = useState<TabKey>('template')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const [site, setSite] = useState<SiteSettingsOut | null>(null)
  const [inquiries, setInquiries] = useState<AdmissionsInquiryOut[]>([])
  const [auditLogs, setAuditLogs] = useState<SystemAuditLogOut[]>([])
  const [retention, setRetention] = useState<DataRetentionPolicyOut>({
    academic_records_years: 10,
    medical_records_years: 7,
    discipline_records_years: 5,
    finance_records_years: 7,
    admissions_inquiries_years: 2,
    inactive_guardian_years: 3,
    dpo_name: null,
    dpo_email: null,
    odpc_registration_number: null,
    child_data_safeguards_note: null,
    last_reviewed_at: null,
  })

  // Editable form fields
  const [templateKey, setTemplateKey] = useState<SiteTemplateKey>('modern_orange')
  const [isPublished, setIsPublished] = useState(true)
  const [tagline, setTagline] = useState('')
  const [heroHeadline, setHeroHeadline] = useState('')
  const [heroSubheadline, setHeroSubheadline] = useState('')
  const [aboutText, setAboutText] = useState('')
  const [missionText, setMissionText] = useState('')
  const [visionText, setVisionText] = useState('')
  const [contactEmail, setContactEmail] = useState('')
  const [contactPhone, setContactPhone] = useState('')
  const [address, setAddress] = useState('')
  const [routes, setRoutes] = useState<CustomPublicRoute[]>([])

  const loadAll = useCallback(async () => {
    if (!activeSchoolId) return
    setLoading(true)
    setError(null)
    try {
      const [siteData, inqData, auditData, retentionData] = await Promise.all([
        apiRequest<SiteSettingsOut>('/api/v1/site-settings', { requireSchool: true }),
        apiRequest<AdmissionsInquiryOut[]>('/api/v1/site-settings/inquiries', {
          requireSchool: true,
        }),
        apiRequest<SystemAuditLogOut[]>('/api/v1/site-settings/audit-logs', {
          requireSchool: true,
        }),
        apiRequest<DataRetentionPolicyOut>('/api/v1/schools/compliance/retention', {
          requireSchool: true,
        }),
      ])
      setSite(siteData)
      setInquiries(inqData)
      setAuditLogs(auditData)
      setRetention(retentionData)
      setTemplateKey(siteData.template_key)
      setIsPublished(siteData.is_published)
      setTagline(siteData.tagline ?? '')
      setHeroHeadline(siteData.hero_headline ?? '')
      setHeroSubheadline(siteData.hero_subheadline ?? '')
      setAboutText(siteData.about_text ?? '')
      setMissionText(siteData.mission_text ?? '')
      setVisionText(siteData.vision_text ?? '')
      setContactEmail(siteData.contact_email ?? '')
      setContactPhone(siteData.contact_phone ?? '')
      setAddress(siteData.physical_address ?? '')
      setRoutes(siteData.custom_routes)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load site settings')
    } finally {
      setLoading(false)
    }
  }, [activeSchoolId])

  useEffect(() => {
    void loadAll()
  }, [loadAll])

  async function handleSaveSite(e: React.FormEvent) {
    e.preventDefault()
    setSaving(true)
    setError(null)
    try {
      const updated = await apiRequest<SiteSettingsOut>('/api/v1/site-settings', {
        method: 'PUT',
        requireSchool: true,
        body: {
          template_key: templateKey,
          is_published: isPublished,
          tagline: tagline.trim() || null,
          hero_headline: heroHeadline.trim() || null,
          hero_subheadline: heroSubheadline.trim() || null,
          about_text: aboutText.trim() || null,
          mission_text: missionText.trim() || null,
          vision_text: visionText.trim() || null,
          contact_email: contactEmail.trim() || null,
          contact_phone: contactPhone.trim() || null,
          physical_address: address.trim() || null,
          accent_color: '#EA580C',
          custom_routes: routes,
        },
      })
      setSite(updated)
      setRoutes(updated.custom_routes)
      setNotice('Public school website template and custom routes saved.')
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save website settings')
    } finally {
      setSaving(false)
    }
  }

  async function handleInquiryStatus(id: string, nextStatus: InquiryStatus) {
    try {
      await apiRequest(`/api/v1/site-settings/inquiries/${id}`, {
        method: 'PATCH',
        requireSchool: true,
        body: { status: nextStatus },
      })
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update inquiry')
    }
  }

  async function handleSaveRetention(e: React.FormEvent) {
    e.preventDefault()
    setSaving(true)
    setError(null)
    try {
      const updated = await apiRequest<DataRetentionPolicyOut>(
        '/api/v1/schools/compliance/retention',
        {
          method: 'PUT',
          requireSchool: true,
          body: {
            academic_records_years: retention.academic_records_years,
            medical_records_years: retention.medical_records_years,
            discipline_records_years: retention.discipline_records_years,
            finance_records_years: retention.finance_records_years,
            admissions_inquiries_years: retention.admissions_inquiries_years,
            inactive_guardian_years: retention.inactive_guardian_years,
            dpo_name: retention.dpo_name?.trim() || null,
            dpo_email: retention.dpo_email?.trim() || null,
            odpc_registration_number: retention.odpc_registration_number?.trim() || null,
            child_data_safeguards_note: retention.child_data_safeguards_note?.trim() || null,
          },
        },
      )
      setRetention(updated)
      setNotice("ODPC children's data retention policy & DPO details saved.")
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save retention policy')
    } finally {
      setSaving(false)
    }
  }

  const publicUrl = site ? `/s/${site.school_slug}` : '/s/school'

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[#EBE5DD] pb-5">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#C2410C]">
            System Admin &amp; Public Presence
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-[#1A1614]">
            School Marketing Site, Custom Routes &amp; Audit Logs
          </h1>
          <p className="mt-1 text-sm text-[#706760]">
            Choose your public front-page template, configure custom public routes connected to live
            backend data, manage admissions inquiries, and inspect system audit logs.
          </p>
        </div>

        {site && (
          <a
            href={publicUrl}
            target="_blank"
            rel="noreferrer"
            className="sk-btn-primary !py-2 !text-xs"
          >
            <Globe className="size-3.5" />
            Preview Live Site ({publicUrl})
            <ExternalLink className="size-3" />
          </a>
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

      {/* Tabs */}
      <div className="inline-flex flex-wrap rounded-lg border border-[#E6DFD6] bg-[#FAF8F5] p-1">
        {(
          [
            { id: 'template', label: 'Templates & Content', icon: LayoutTemplate },
            { id: 'routes', label: `Custom Public Routes (${routes.length})`, icon: RouteIcon },
            { id: 'inquiries', label: `Admissions Inquiries (${inquiries.length})`, icon: Inbox },
            { id: 'retention', label: 'ODPC Data Retention', icon: ShieldCheck },
            { id: 'audit', label: `Audit Logs (${auditLogs.length})`, icon: History },
          ] as const
        ).map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            type="button"
            onClick={() => setTab(id)}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold ${
              tab === id
                ? 'bg-white text-[#1A1614] shadow-xs ring-1 ring-[#E6DFD6]'
                : 'text-[#706760]'
            }`}
          >
            <Icon className="size-3.5 text-[#EA580C]" />
            {label}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="sk-card p-8 text-center text-sm text-[#706760]">Loading settings...</div>
      ) : (
        <>
          {/* TAB 1: TEMPLATES & CONTENT */}
          {tab === 'template' && (
            <form onSubmit={handleSaveSite} className="space-y-5">
              <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                {TEMPLATES.map((tpl) => {
                  const selected = templateKey === tpl.key
                  return (
                    <button
                      key={tpl.key}
                      type="button"
                      onClick={() => setTemplateKey(tpl.key)}
                      className={`sk-card overflow-hidden p-4 text-left transition ${
                        selected ? 'ring-2 ring-[#EA580C]' : 'hover:border-[#CFC5B9]'
                      }`}
                    >
                      <div className={`h-16 rounded-lg bg-gradient-to-r ${tpl.swatch}`} />
                      <div className="mt-3 flex items-center justify-between">
                        <h3 className="text-sm font-bold text-[#1A1614]">{tpl.name}</h3>
                        {selected && (
                          <span className="rounded bg-[#FFF4EC] px-2 py-0.5 text-[10px] font-bold text-[#C2410C]">
                            Active
                          </span>
                        )}
                      </div>
                      <p className="mt-1 text-xs text-[#706760]">{tpl.desc}</p>
                    </button>
                  )
                })}
              </div>

              <div className="sk-card space-y-3 p-5">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-bold text-[#1A1614]">Front-Page Content &amp; Contact</h2>
                  <label className="inline-flex items-center gap-2 text-xs font-medium text-[#5C534C]">
                    <input
                      type="checkbox"
                      checked={isPublished}
                      onChange={(e) => setIsPublished(e.target.checked)}
                      className="accent-[#EA580C]"
                    />
                    Publish Public Website
                  </label>
                </div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <input
                    value={heroHeadline}
                    onChange={(e) => setHeroHeadline(e.target.value)}
                    placeholder="Hero Headline"
                    className="sk-input text-xs"
                  />
                  <input
                    value={tagline}
                    onChange={(e) => setTagline(e.target.value)}
                    placeholder="Tagline / Motto"
                    className="sk-input text-xs"
                  />
                </div>
                <textarea
                  rows={2}
                  value={heroSubheadline}
                  onChange={(e) => setHeroSubheadline(e.target.value)}
                  placeholder="Hero subheadline..."
                  className="sk-input w-full text-xs"
                />
                <textarea
                  rows={3}
                  value={aboutText}
                  onChange={(e) => setAboutText(e.target.value)}
                  placeholder="About the school..."
                  className="sk-input w-full text-xs"
                />
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <input
                    value={missionText}
                    onChange={(e) => setMissionText(e.target.value)}
                    placeholder="School Mission"
                    className="sk-input text-xs"
                  />
                  <input
                    value={visionText}
                    onChange={(e) => setVisionText(e.target.value)}
                    placeholder="School Vision"
                    className="sk-input text-xs"
                  />
                </div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <input
                    value={contactPhone}
                    onChange={(e) => setContactPhone(e.target.value)}
                    placeholder="Contact Phone"
                    className="sk-input font-mono text-xs"
                  />
                  <input
                    value={contactEmail}
                    onChange={(e) => setContactEmail(e.target.value)}
                    placeholder="Admissions Email"
                    className="sk-input text-xs"
                  />
                  <input
                    value={address}
                    onChange={(e) => setAddress(e.target.value)}
                    placeholder="Physical Address / Town"
                    className="sk-input text-xs"
                  />
                </div>
                <div className="flex justify-end pt-2">
                  <button type="submit" disabled={saving} className="sk-btn-primary !text-xs">
                    {saving ? 'Saving...' : 'Save Website Settings'}
                  </button>
                </div>
              </div>
            </form>
          )}

          {/* TAB 2: CUSTOM PUBLIC ROUTES */}
          {tab === 'routes' && (
            <form onSubmit={handleSaveSite} className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs text-[#706760]">
                  Custom pages are served at{' '}
                  <code className="rounded bg-[#F7F4F0] px-1.5 py-0.5 font-mono text-[#C2410C]">
                    /s/{site?.school_slug}/&lt;slug&gt;
                  </code>{' '}
                  without colliding with internal app routes (e.g. <code>/dashboard</code>).
                </p>
                <button
                  type="button"
                  onClick={() =>
                    setRoutes((prev) => [
                      ...prev,
                      {
                        slug: `page-${prev.length + 1}`,
                        title: 'New School Page',
                        nav_label: 'New Page',
                        body_markdown: '',
                        show_live_events: false,
                        show_live_academics: false,
                        show_inquiry_form: false,
                      },
                    ])
                  }
                  className="sk-btn-secondary !text-xs"
                >
                  <Plus className="size-3.5 text-[#EA580C]" />
                  Add Custom Route
                </button>
              </div>

              <div className="space-y-3">
                {routes.map((rt, idx) => (
                  <div key={idx} className="sk-card space-y-2.5 p-4">
                    <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-12">
                      <input
                        required
                        value={rt.slug}
                        onChange={(e) => {
                          const next = [...routes]
                          next[idx] = { ...next[idx], slug: e.target.value.toLowerCase() }
                          setRoutes(next)
                        }}
                        placeholder="slug (e.g. admissions)"
                        className="sk-input font-mono text-xs sm:col-span-3"
                      />
                      <input
                        required
                        value={rt.nav_label}
                        onChange={(e) => {
                          const next = [...routes]
                          next[idx] = { ...next[idx], nav_label: e.target.value }
                          setRoutes(next)
                        }}
                        placeholder="Nav Label"
                        className="sk-input text-xs sm:col-span-3"
                      />
                      <input
                        required
                        value={rt.title}
                        onChange={(e) => {
                          const next = [...routes]
                          next[idx] = { ...next[idx], title: e.target.value }
                          setRoutes(next)
                        }}
                        placeholder="Page Headline"
                        className="sk-input text-xs sm:col-span-5"
                      />
                      <button
                        type="button"
                        onClick={() => setRoutes((prev) => prev.filter((_, i) => i !== idx))}
                        className="rounded p-1.5 text-[#9A9087] hover:text-red-600 sm:col-span-1"
                      >
                        <Trash2 className="size-4" />
                      </button>
                    </div>
                    <textarea
                      rows={2}
                      value={rt.body_markdown}
                      onChange={(e) => {
                        const next = [...routes]
                        next[idx] = { ...next[idx], body_markdown: e.target.value }
                        setRoutes(next)
                      }}
                      placeholder="Page content..."
                      className="sk-input w-full text-xs"
                    />
                    <div className="flex flex-wrap gap-4 text-xs text-[#5C534C]">
                      <label className="inline-flex items-center gap-1.5">
                        <input
                          type="checkbox"
                          checked={rt.show_live_academics}
                          onChange={(e) => {
                            const next = [...routes]
                            next[idx] = { ...next[idx], show_live_academics: e.target.checked }
                            setRoutes(next)
                          }}
                          className="accent-[#EA580C]"
                        />
                        Embed Live Academics &amp; Learning Areas
                      </label>
                      <label className="inline-flex items-center gap-1.5">
                        <input
                          type="checkbox"
                          checked={rt.show_live_events}
                          onChange={(e) => {
                            const next = [...routes]
                            next[idx] = { ...next[idx], show_live_events: e.target.checked }
                            setRoutes(next)
                          }}
                          className="accent-[#EA580C]"
                        />
                        Embed Live Games &amp; Events Calendar
                      </label>
                      <label className="inline-flex items-center gap-1.5">
                        <input
                          type="checkbox"
                          checked={rt.show_inquiry_form}
                          onChange={(e) => {
                            const next = [...routes]
                            next[idx] = { ...next[idx], show_inquiry_form: e.target.checked }
                            setRoutes(next)
                          }}
                          className="accent-[#EA580C]"
                        />
                        Embed Admissions Inquiry Form
                      </label>
                    </div>
                  </div>
                ))}
              </div>

              <div className="flex justify-end">
                <button type="submit" disabled={saving} className="sk-btn-primary !text-xs">
                  {saving ? 'Saving Routes...' : 'Save Custom Routes'}
                </button>
              </div>
            </form>
          )}

          {/* TAB 3: ADMISSIONS INQUIRIES */}
          {tab === 'inquiries' && (
            <div className="sk-card divide-y divide-[#F2ECE5]">
              {inquiries.length === 0 ? (
                <div className="p-8 text-center text-sm text-[#706760]">
                  No public admissions inquiries received yet.
                </div>
              ) : (
                inquiries.map((inq) => (
                  <div
                    key={inq.id}
                    className="flex flex-wrap items-start justify-between gap-3 p-4 text-xs"
                  >
                    <div>
                      <p className="font-bold text-[#1A1614]">
                        {inq.learner_name}{' '}
                        <span className="font-normal text-[#706760]">
                          ({inq.target_grade ?? 'Grade TBD'} · {inq.boarding_preference})
                        </span>
                      </p>
                      <p className="mt-0.5 text-[#5C534C]">
                        Parent: <strong>{inq.parent_name}</strong> ·{' '}
                        <span className="font-mono">{inq.parent_phone}</span>
                        {inq.parent_email ? ` · ${inq.parent_email}` : ''}
                      </p>
                      {inq.message && <p className="mt-1 text-[#2E2824]">{inq.message}</p>}
                    </div>
                    <div className="flex items-center gap-1.5">
                      <span className="rounded bg-[#FFF4EC] px-2 py-0.5 text-[10px] font-bold uppercase text-[#C2410C]">
                        {inq.status}
                      </span>
                      {(['contacted', 'enrolled', 'archived'] as InquiryStatus[]).map((st) => (
                        <button
                          key={st}
                          type="button"
                          onClick={() => void handleInquiryStatus(inq.id, st)}
                          className="sk-btn-secondary !px-2 !py-1 !text-[10px] capitalize"
                        >
                          {st}
                        </button>
                      ))}
                    </div>
                  </div>
                ))
              )}
            </div>
          )}

          {/* TAB 4: ODPC DATA RETENTION & DPO */}
          {tab === 'retention' && (
            <form onSubmit={(e) => void handleSaveRetention(e)} className="sk-card space-y-5 p-6">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h2 className="text-sm font-bold text-[#1A1614]">
                    Kenya ODPC Children&apos;s Data Retention Schedule
                  </h2>
                  <p className="mt-0.5 text-xs text-[#706760]">
                    Configure how long learner records are retained after exit and register your
                    Data Protection Officer (DPO).
                  </p>
                </div>
                {retention.last_reviewed_at && (
                  <span className="text-xs tabular-nums text-[#706760]">
                    Last reviewed {retention.last_reviewed_at.slice(0, 10)}
                  </span>
                )}
              </div>

              <div className="grid gap-3 sm:grid-cols-3">
                {(
                  [
                    ['academic_records_years', 'Academic & KNEC records (yrs)'],
                    ['medical_records_years', 'Medical & clinic records (yrs)'],
                    ['discipline_records_years', 'Discipline records (yrs)'],
                    ['finance_records_years', 'Finance & fee ledgers (yrs)'],
                    ['admissions_inquiries_years', 'Admissions inquiries (yrs)'],
                    ['inactive_guardian_years', 'Inactive guardian accounts (yrs)'],
                  ] as const
                ).map(([field, label]) => (
                  <label key={field} className="block space-y-1 text-xs">
                    <span className="font-medium text-[#4F4742]">{label}</span>
                    <input
                      type="number"
                      min={1}
                      max={50}
                      value={retention[field]}
                      onChange={(e) =>
                        setRetention((prev) => ({ ...prev, [field]: Number(e.target.value) || 1 }))
                      }
                      className="sk-input w-full tabular-nums"
                    />
                  </label>
                ))}
              </div>

              <div className="grid gap-3 border-t border-[#F2ECE5] pt-4 sm:grid-cols-3">
                <label className="block space-y-1 text-xs">
                  <span className="font-medium text-[#4F4742]">Data Protection Officer (Name)</span>
                  <input
                    type="text"
                    placeholder="e.g. Grace Mutiso"
                    value={retention.dpo_name ?? ''}
                    onChange={(e) =>
                      setRetention((prev) => ({ ...prev, dpo_name: e.target.value }))
                    }
                    className="sk-input w-full"
                  />
                </label>
                <label className="block space-y-1 text-xs">
                  <span className="font-medium text-[#4F4742]">DPO Contact Email</span>
                  <input
                    type="email"
                    placeholder="dpo@school.ac.ke"
                    value={retention.dpo_email ?? ''}
                    onChange={(e) =>
                      setRetention((prev) => ({ ...prev, dpo_email: e.target.value }))
                    }
                    className="sk-input w-full"
                  />
                </label>
                <label className="block space-y-1 text-xs">
                  <span className="font-medium text-[#4F4742]">ODPC Registration Number</span>
                  <input
                    type="text"
                    placeholder="e.g. ODPC-KE-2026-..."
                    value={retention.odpc_registration_number ?? ''}
                    onChange={(e) =>
                      setRetention((prev) => ({
                        ...prev,
                        odpc_registration_number: e.target.value,
                      }))
                    }
                    className="sk-input w-full tabular-nums"
                  />
                </label>
              </div>

              <label className="block space-y-1 text-xs">
                <span className="font-medium text-[#4F4742]">Child Data Safeguards Statement</span>
                <textarea
                  rows={3}
                  value={retention.child_data_safeguards_note ?? ''}
                  onChange={(e) =>
                    setRetention((prev) => ({
                      ...prev,
                      child_data_safeguards_note: e.target.value,
                    }))
                  }
                  className="sk-input w-full"
                />
              </label>

              <div className="flex justify-end">
                <button type="submit" disabled={saving} className="sk-btn-primary">
                  {saving ? 'Saving...' : 'Save ODPC Retention Policy'}
                </button>
              </div>
            </form>
          )}

          {/* TAB 5: SYSTEM AUDIT LOGS */}
          {tab === 'audit' && (
            <div className="sk-card overflow-hidden">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#EBE5DD] bg-[#FAF8F5] text-[11px] uppercase tracking-wider text-[#706760]">
                  <tr>
                    <th className="px-4 py-3 font-semibold">Timestamp</th>
                    <th className="px-4 py-3 font-semibold">Actor</th>
                    <th className="px-4 py-3 font-semibold">Action</th>
                    <th className="px-4 py-3 font-semibold">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F2ECE5]">
                  {auditLogs.map((log) => (
                    <tr key={log.id}>
                      <td className="px-4 py-2.5 font-mono text-[11px] text-[#706760]">
                        {log.created_at.slice(0, 19).replace('T', ' ')}
                      </td>
                      <td className="px-4 py-2.5 font-medium text-[#1A1614]">
                        {log.actor_name ?? 'System'}
                      </td>
                      <td className="px-4 py-2.5 font-mono font-semibold text-[#C2410C]">
                        {log.action}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[11px] text-[#5C534C]">
                        {JSON.stringify(log.details_json)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </div>
  )
}
