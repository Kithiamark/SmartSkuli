import { ArrowRight, BookOpen, CalendarDays, CheckCircle2, Mail, MapPin, Phone } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'

import type { PublicSchoolSiteOut, SiteTemplateKey } from '../../lib/types'

interface Props {
  forcedPageSlug?: string
}

const THEME_STYLES: Record<
  SiteTemplateKey,
  {
    headerBg: string
    heroBg: string
    accentText: string
    accentBtn: string
    badgeBg: string
  }
> = {
  modern_orange: {
    headerBg: 'bg-white border-b border-[#EBE5DD] text-[#1A1614]',
    heroBg: 'bg-[#FAF8F5] text-[#1A1614]',
    accentText: 'text-[#C2410C]',
    accentBtn: 'bg-[#EA580C] hover:bg-[#C2410C] text-white',
    badgeBg: 'bg-[#FFF4EC] text-[#C2410C]',
  },
  classic_academy: {
    headerBg: 'bg-[#0F172A] border-b border-slate-800 text-white',
    heroBg: 'bg-[#1E293B] text-white',
    accentText: 'text-amber-500',
    accentBtn: 'bg-amber-600 hover:bg-amber-700 text-white',
    badgeBg: 'bg-amber-500/20 text-amber-300',
  },
  cbc_vibrant: {
    headerBg: 'bg-white border-b border-emerald-100 text-[#1A1614]',
    heroBg: 'bg-emerald-950 text-white',
    accentText: 'text-emerald-600',
    accentBtn: 'bg-emerald-600 hover:bg-emerald-700 text-white',
    badgeBg: 'bg-emerald-500/20 text-emerald-200',
  },
}

export function PublicSitePage({ forcedPageSlug }: Props) {
  const { schoolSlug, pageSlug } = useParams()
  const activeSlug = forcedPageSlug ?? pageSlug ?? ''

  const [site, setSite] = useState<PublicSchoolSiteOut | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  // Public Admissions Inquiry form
  const [parentName, setParentName] = useState('')
  const [parentPhone, setParentPhone] = useState('')
  const [parentEmail, setParentEmail] = useState('')
  const [learnerName, setLearnerName] = useState('')
  const [targetGrade, setTargetGrade] = useState('')
  const [boardingPref, setBoardingPref] = useState<'day' | 'boarding'>('day')
  const [message, setMessage] = useState('')
  const [submitted, setSubmitted] = useState(false)
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    const apiBase = import.meta.env.VITE_API_BASE_URL ?? ''
    const url = schoolSlug
      ? `${apiBase}/api/v1/public/${schoolSlug}`
      : `${apiBase}/api/v1/public/default-site`
    setLoading(true)
    fetch(url)
      .then(async (res) => {
        if (!res.ok) throw new Error('School website not found or unpublished')
        return (await res.json()) as PublicSchoolSiteOut
      })
      .then((data) => {
        setSite(data)
        setError(null)
      })
      .catch((err) => setError(err instanceof Error ? err.message : 'Unable to load website'))
      .finally(() => setLoading(false))
  }, [schoolSlug])

  async function handleSubmitInquiry(e: React.FormEvent) {
    e.preventDefault()
    if (!site) return
    setSubmitting(true)
    try {
      const apiBase = import.meta.env.VITE_API_BASE_URL ?? ''
      const res = await fetch(`${apiBase}/api/v1/public/${site.school_slug}/inquiries`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          parent_name: parentName.trim(),
          parent_phone: parentPhone.trim(),
          parent_email: parentEmail.trim() || null,
          learner_name: learnerName.trim(),
          target_grade: targetGrade.trim() || null,
          boarding_preference: boardingPref,
          message: message.trim() || null,
        }),
      })
      if (!res.ok) throw new Error('Could not submit inquiry')
      setSubmitted(true)
      setParentName('')
      setParentPhone('')
      setParentEmail('')
      setLearnerName('')
      setMessage('')
    } catch {
      setError('Failed to submit inquiry. Please try again.')
    } finally {
      setSubmitting(false)
    }
  }

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#FAF8F5] text-sm text-[#706760]">
        Loading school website...
      </div>
    )
  }

  if (error || !site) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center bg-[#FAF8F5] p-6 text-center">
        <h1 className="text-xl font-bold text-[#1A1614]">{error ?? 'School site unavailable'}</h1>
        <Link to="/login" className="mt-4 rounded-lg bg-[#EA580C] px-4 py-2 text-xs font-semibold text-white">
          Go to SmartSkuli Portal
        </Link>
      </div>
    )
  }

  const theme = THEME_STYLES[site.template_key] ?? THEME_STYLES.modern_orange
  const basePrefix = `/s/${site.school_slug}`
  const activeRoute = activeSlug
    ? site.custom_routes.find((r) => r.slug === activeSlug) ?? null
    : null

  return (
    <div className="min-h-screen bg-white text-[#1A1614]">
      {/* Top Navigation */}
      <header className={`sticky top-0 z-20 ${theme.headerBg}`}>
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-5 py-3.5">
          <Link to={basePrefix} className="text-base font-extrabold tracking-tight">
            {site.school_name}
          </Link>
          <nav className="flex flex-wrap items-center gap-4 text-xs font-semibold">
            <Link to={basePrefix} className="hover:opacity-80">
              Home
            </Link>
            {site.custom_routes.map((r) => (
              <Link key={r.slug} to={`${basePrefix}/${r.slug}`} className="hover:opacity-80">
                {r.nav_label}
              </Link>
            ))}
            <Link
              to="/login"
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${theme.accentBtn}`}
            >
              Portal Sign In
            </Link>
          </nav>
        </div>
      </header>

      {/* Hero or Custom Route Header */}
      <section className={`${theme.heroBg} px-5 py-14 sm:py-20`}>
        <div className="mx-auto max-w-5xl">
          <span
            className={`inline-block rounded-full px-3 py-1 text-[11px] font-bold uppercase tracking-wider ${theme.badgeBg}`}
          >
            {site.curriculum_preset.toUpperCase()} Curriculum · {site.tagline}
          </span>
          <h1 className="mt-4 max-w-3xl text-3xl font-extrabold tracking-tight sm:text-5xl">
            {activeRoute ? activeRoute.title : site.hero_headline}
          </h1>
          <p className="mt-4 max-w-2xl text-sm leading-relaxed opacity-85 sm:text-base">
            {activeRoute ? activeRoute.body_markdown : site.hero_subheadline}
          </p>
          {!activeRoute && (
            <div className="mt-6 flex flex-wrap gap-3">
              <Link
                to={`${basePrefix}/${site.custom_routes[0]?.slug ?? 'admissions'}`}
                className={`inline-flex items-center gap-2 rounded-lg px-5 py-2.5 text-xs font-bold transition ${theme.accentBtn}`}
              >
                Apply for Admission
                <ArrowRight className="size-3.5" />
              </Link>
            </div>
          )}
        </div>
      </section>

      {/* Dynamic Body Sections Connected to Live Backend Data */}
      <main className="mx-auto max-w-5xl space-y-12 px-5 py-12">
        {!activeRoute && (site.about_text || site.mission_text || site.vision_text) && (
          <section className="grid grid-cols-1 gap-6 md:grid-cols-3">
            {site.about_text && (
              <div className="rounded-xl border border-[#EBE5DD] bg-[#FAF8F5] p-5 md:col-span-3">
                <h2 className="text-base font-bold text-[#1A1614]">About {site.school_name}</h2>
                <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-[#4A423C]">
                  {site.about_text}
                </p>
              </div>
            )}
            {site.mission_text && (
              <div className="rounded-xl border border-[#EBE5DD] p-5 md:col-span-2">
                <h3 className={`text-xs font-bold uppercase tracking-wider ${theme.accentText}`}>
                  Our Mission
                </h3>
                <p className="mt-1.5 text-sm text-[#4A423C]">{site.mission_text}</p>
              </div>
            )}
            {site.vision_text && (
              <div className="rounded-xl border border-[#EBE5DD] p-5">
                <h3 className={`text-xs font-bold uppercase tracking-wider ${theme.accentText}`}>
                  Our Vision
                </h3>
                <p className="mt-1.5 text-sm text-[#4A423C]">{site.vision_text}</p>
              </div>
            )}
          </section>
        )}

        {/* Live Academics Block */}
        {(!activeRoute || activeRoute.show_live_academics) && site.grade_levels.length > 0 && (
          <section className="space-y-4">
            <div className="flex items-center gap-2">
              <BookOpen className={`size-5 ${theme.accentText}`} />
              <h2 className="text-lg font-bold text-[#1A1614]">
                Live Academic Levels &amp; Learning Areas
              </h2>
            </div>
            <div className="flex flex-wrap gap-2">
              {site.grade_levels.map((g) => (
                <span
                  key={g}
                  className="rounded-lg border border-[#EBE5DD] bg-[#FAF8F5] px-3 py-1.5 text-xs font-semibold text-[#1A1614]"
                >
                  {g}
                </span>
              ))}
            </div>
            <div className="flex flex-wrap gap-1.5">
              {site.subjects.map((s) => (
                <span
                  key={s}
                  className="rounded-full bg-[#FFF4EC] px-2.5 py-1 text-[11px] font-medium text-[#C2410C]"
                >
                  {s}
                </span>
              ))}
            </div>
          </section>
        )}

        {/* Live Upcoming Events Block */}
        {(!activeRoute || activeRoute.show_live_events) && site.upcoming_events.length > 0 && (
          <section className="space-y-4">
            <div className="flex items-center gap-2">
              <CalendarDays className={`size-5 ${theme.accentText}`} />
              <h2 className="text-lg font-bold text-[#1A1614]">School Events &amp; Sports Calendar</h2>
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {site.upcoming_events.map((ev, idx) => (
                <div key={idx} className="rounded-xl border border-[#EBE5DD] p-4">
                  <p className="font-mono text-[11px] font-semibold text-[#C2410C]">
                    {ev.event_date} · {ev.competition_level.replace('_', ' ').toUpperCase()}
                  </p>
                  <h3 className="mt-1 text-sm font-bold text-[#1A1614]">{ev.title}</h3>
                  {ev.venue && <p className="mt-0.5 text-xs text-[#706760]">{ev.venue}</p>}
                </div>
              ))}
            </div>
          </section>
        )}

        {/* Live Admissions Inquiry Form */}
        {(!activeRoute || activeRoute.show_inquiry_form) && (
          <section className="rounded-2xl border border-[#EBE5DD] bg-[#FAF8F5] p-6">
            <h2 className="text-lg font-bold text-[#1A1614]">Admissions Inquiry</h2>
            <p className="mt-1 text-xs text-[#706760]">
              Submit your contact details below and our Admissions Office will reach out promptly.
            </p>
            {submitted ? (
              <div className="mt-4 flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">
                <CheckCircle2 className="size-4 shrink-0" />
                Thank you! Your admissions inquiry has been received by {site.school_name}.
              </div>
            ) : (
              <form onSubmit={handleSubmitInquiry} className="mt-4 space-y-3">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <input
                    required
                    value={parentName}
                    onChange={(e) => setParentName(e.target.value)}
                    placeholder="Parent / Guardian Name *"
                    className="sk-input bg-white text-xs"
                  />
                  <input
                    required
                    value={parentPhone}
                    onChange={(e) => setParentPhone(e.target.value)}
                    placeholder="Phone Number (07xx...) *"
                    className="sk-input bg-white font-mono text-xs"
                  />
                  <input
                    type="email"
                    value={parentEmail}
                    onChange={(e) => setParentEmail(e.target.value)}
                    placeholder="Email (optional)"
                    className="sk-input bg-white text-xs"
                  />
                  <input
                    required
                    value={learnerName}
                    onChange={(e) => setLearnerName(e.target.value)}
                    placeholder="Prospective Learner Name *"
                    className="sk-input bg-white text-xs"
                  />
                  <input
                    value={targetGrade}
                    onChange={(e) => setTargetGrade(e.target.value)}
                    placeholder="Target Grade (e.g. Grade 7)"
                    className="sk-input bg-white text-xs"
                  />
                  <select
                    value={boardingPref}
                    onChange={(e) => setBoardingPref(e.target.value as 'day' | 'boarding')}
                    className="sk-input bg-white text-xs"
                  >
                    <option value="day">Day Scholar</option>
                    <option value="boarding">Boarding</option>
                  </select>
                </div>
                <textarea
                  rows={2}
                  value={message}
                  onChange={(e) => setMessage(e.target.value)}
                  placeholder="Questions about fees, transport, or campus tour..."
                  className="sk-input w-full bg-white text-xs"
                />
                <button
                  type="submit"
                  disabled={submitting}
                  className={`rounded-lg px-5 py-2 text-xs font-bold transition ${theme.accentBtn}`}
                >
                  {submitting ? 'Submitting...' : 'Submit Admissions Inquiry'}
                </button>
              </form>
            )}
          </section>
        )}
      </main>

      {/* Footer */}
      <footer className="border-t border-[#EBE5DD] bg-[#FAF8F5] px-5 py-8 text-xs text-[#706760]">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-4">
            {site.contact_phone && (
              <span className="inline-flex items-center gap-1 font-mono">
                <Phone className="size-3.5 text-[#EA580C]" /> {site.contact_phone}
              </span>
            )}
            {site.contact_email && (
              <span className="inline-flex items-center gap-1">
                <Mail className="size-3.5 text-[#EA580C]" /> {site.contact_email}
              </span>
            )}
            {site.physical_address && (
              <span className="inline-flex items-center gap-1">
                <MapPin className="size-3.5 text-[#EA580C]" /> {site.physical_address}
              </span>
            )}
          </div>
          <span>Powered by SmartSkuli</span>
        </div>
      </footer>
    </div>
  )
}
