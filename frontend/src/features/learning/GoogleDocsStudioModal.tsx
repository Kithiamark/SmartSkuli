import { Check, Copy, ExternalLink, FileText, Plus, Save, X } from 'lucide-react'
import { useEffect, useState } from 'react'

import { apiRequest } from '../../lib/api'
import type { CatAssessmentDetailOut } from '../../lib/types'

interface Props {
  schoolName: string
  assessment: CatAssessmentDetailOut | null
  onClose: () => void
  onSaved: (updated: CatAssessmentDetailOut) => void
}

function toEmbeddableGoogleDocsUrl(rawUrl: string): string | null {
  const trimmed = rawUrl.trim()
  if (!trimmed) return null
  // Extract Google Doc ID from standard share/edit/preview URLs
  const docMatch = trimmed.match(/docs\.google\.com\/document\/d\/([a-zA-Z0-9_-]+)/)
  if (docMatch) {
    return `https://docs.google.com/document/d/${docMatch[1]}/edit?rm=minimal`
  }
  const formMatch = trimmed.match(/docs\.google\.com\/forms\/d\/([a-zA-Z0-9_-]+)/)
  if (formMatch) {
    return `https://docs.google.com/forms/d/${formMatch[1]}/edit`
  }
  const driveMatch = trimmed.match(/drive\.google\.com\/file\/d\/([a-zA-Z0-9_-]+)/)
  if (driveMatch) {
    return `https://drive.google.com/file/d/${driveMatch[1]}/preview`
  }
  return trimmed.startsWith('https://') ? trimmed : null
}

function buildKnecHeaderTemplate(schoolName: string, assessment: CatAssessmentDetailOut | null): string {
  const title = assessment?.title || 'TERM 1 CONTINUOUS ASSESSMENT TEST (CAT 1)'
  const subject = assessment?.subject_name || 'MATHEMATICS'
  const paperCode = assessment?.paper_code || '121/1'
  const dept = assessment?.department_name || 'DEPARTMENT OF MATHEMATICS'
  const duration = assessment?.duration_minutes ?? 60
  const totalMarks = assessment?.total_marks ?? 50
  return [
    schoolName.toUpperCase(),
    dept.toUpperCase(),
    `${title.toUpperCase()} — ${subject.toUpperCase()} (${paperCode})`,
    `TIME: ${duration} MINUTES    |    TOTAL MARKS: ${totalMarks}`,
    '────────────────────────────────────────────────────────────────────',
    'NAME: ........................................   ADM NO: ..............',
    'STREAM: ..................   DATE: ..............   SIGN: .............',
    '────────────────────────────────────────────────────────────────────',
    'INSTRUCTIONS TO CANDIDATES:',
    '1. Write your Name, Admission Number and Stream in the spaces provided above.',
    '2. Answer ALL questions in the spaces provided.',
    '3. Show all working clearly; marks may be awarded for valid method.',
    '',
    'SECTION A (20 MARKS)',
    '1. [Write Question 1 here]                                     (2 marks)',
    '',
    '2. [Write Question 2 here]                                     (3 marks)',
  ].join('\n')
}

export function GoogleDocsStudioModal({ schoolName, assessment, onClose, onSaved }: Props) {
  const [docUrl, setDocUrl] = useState(assessment?.google_doc_url ?? '')
  const [saving, setSaving] = useState(false)
  const [copied, setCopied] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  useEffect(() => {
    setDocUrl(assessment?.google_doc_url ?? '')
  }, [assessment?.id, assessment?.google_doc_url])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  const embedUrl = toEmbeddableGoogleDocsUrl(docUrl)
  const canSaveToAssessment = Boolean(assessment && assessment.visibility === 'school_private')

  async function handleSaveUrl() {
    if (!assessment) return
    setSaving(true)
    setError(null)
    setNotice(null)
    try {
      const updated = await apiRequest<CatAssessmentDetailOut>(
        `/api/v1/learning/assessments/${assessment.id}`,
        {
          method: 'PATCH',
          requireSchool: true,
          body: { google_doc_url: docUrl.trim() || '' },
        },
      )
      onSaved(updated)
      setNotice('Google Doc linked to this exam paper.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save Google Docs link')
    } finally {
      setSaving(false)
    }
  }

  async function handleCopyTemplate() {
    const template = buildKnecHeaderTemplate(schoolName, assessment)
    try {
      await navigator.clipboard.writeText(template)
      setCopied(true)
      setTimeout(() => setCopied(false), 2500)
    } catch {
      setError('Clipboard unavailable — please copy manually.')
    }
  }

  return (
    <div
      className="no-print fixed inset-0 z-50 flex items-center justify-center bg-[#1A1614]/50 p-3 backdrop-blur-[2px] sm:p-5"
      role="dialog"
      aria-modal="true"
      aria-label="Google Docs Exam Studio"
    >
      <div className="flex h-[90vh] w-full max-w-6xl flex-col overflow-hidden rounded-xl border border-[#DFD8CE] bg-white shadow-2xl">
        {/* Top Studio Toolbar */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#EBE5DD] bg-[#FAF8F5] px-4 py-3">
          <div className="flex min-w-0 items-center gap-2.5">
            <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-[#FFF4EC] text-[#EA580C]">
              <FileText className="size-4" />
            </span>
            <div className="min-w-0">
              <h2 className="truncate text-sm font-bold text-[#1A1614]">
                Google Docs Exam Studio
                {assessment ? ` · ${assessment.title}` : ''}
              </h2>
              <p className="text-[11px] text-[#706760]">
                Draft exams & CATs directly inside Google Docs, then print or upload the final PDF.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <a
              href="https://docs.google.com/document/create"
              target="_blank"
              rel="noreferrer"
              className="sk-btn-secondary !py-1.5 !text-xs"
            >
              <Plus className="size-3.5" />
              New Blank Google Doc
            </a>
            <button
              type="button"
              onClick={() => void handleCopyTemplate()}
              className="sk-btn-secondary !py-1.5 !text-xs"
            >
              {copied ? <Check className="size-3.5 text-emerald-600" /> : <Copy className="size-3.5" />}
              {copied ? 'KNEC Header Copied!' : 'Copy KNEC Exam Header'}
            </button>
            {docUrl.trim() && (
              <a
                href={docUrl.trim()}
                target="_blank"
                rel="noreferrer"
                className="sk-btn-secondary !py-1.5 !text-xs"
              >
                <ExternalLink className="size-3.5" />
                Open Full Tab
              </a>
            )}
            <button
              type="button"
              onClick={onClose}
              aria-label="Close studio"
              className="rounded-lg p-1.5 text-[#706760] hover:bg-[#EFEAE3] hover:text-[#1A1614]"
            >
              <X className="size-4" />
            </button>
          </div>
        </div>

        {/* Link Bar */}
        <div className="flex flex-wrap items-center gap-2 border-b border-[#EBE5DD] bg-white px-4 py-2.5">
          <input
            type="url"
            value={docUrl}
            onChange={(e) => setDocUrl(e.target.value)}
            placeholder="Paste Google Docs share link (e.g. https://docs.google.com/document/d/.../edit)"
            className="sk-input min-w-[260px] flex-1 !py-1.5 text-xs"
          />
          {canSaveToAssessment && (
            <button
              type="button"
              disabled={saving}
              onClick={() => void handleSaveUrl()}
              className="sk-btn-primary !py-1.5 !text-xs"
            >
              <Save className="size-3.5" />
              {saving ? 'Saving...' : 'Save Link to Paper'}
            </button>
          )}
          {notice && <span className="text-xs font-medium text-emerald-700">{notice}</span>}
          {error && <span className="text-xs font-medium text-red-600">{error}</span>}
        </div>

        {/* Embedded Google Docs Canvas */}
        <div className="relative flex-1 bg-[#F7F4F0]">
          {embedUrl ? (
            <iframe
              key={embedUrl}
              src={embedUrl}
              title="Google Docs Exam Editor"
              className="h-full w-full border-0 bg-white"
              allow="clipboard-read; clipboard-write"
            />
          ) : (
            <div className="flex h-full flex-col items-center justify-center px-6 text-center">
              <div className="max-w-lg rounded-xl border border-[#E6DFD6] bg-white p-6 shadow-xs">
                <p className="text-sm font-semibold text-[#1A1614]">
                  No Google Doc linked yet
                </p>
                <ol className="mt-3 space-y-2 text-left text-xs text-[#5C534C]">
                  <li>
                    <span className="font-semibold text-[#1A1614]">1.</span> Click{' '}
                    <span className="font-semibold text-[#EA580C]">New Blank Google Doc</span> above
                    to open a fresh document in your Google account.
                  </li>
                  <li>
                    <span className="font-semibold text-[#1A1614]">2.</span> Click{' '}
                    <span className="font-semibold text-[#1A1614]">Copy KNEC Exam Header</span> and
                    paste it at the top of your Google Doc.
                  </li>
                  <li>
                    <span className="font-semibold text-[#1A1614]">3.</span> In Google Docs, click{' '}
                    <span className="font-semibold text-[#1A1614]">Share → Anyone with the link</span>{' '}
                    (Editor or Viewer), then paste the URL into the box above to work on it right
                    inside SmartSkuli.
                  </li>
                </ol>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
