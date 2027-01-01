import { Download, Printer, ShieldAlert, X } from 'lucide-react'
import { useState } from 'react'

import type { CatAssessmentDetailOut } from '../../lib/types'

interface Props {
  schoolName: string
  assessment: CatAssessmentDetailOut
  isStaff: boolean
  initialMode?: 'paper' | 'marking_scheme'
  onClose: () => void
}

export function KnecPrintablePaperModal({
  schoolName,
  assessment,
  isStaff,
  initialMode = 'paper',
  onClose,
}: Props) {
  const [mode, setMode] = useState<'paper' | 'marking_scheme'>(
    isStaff ? initialMode : 'paper',
  )

  const handlePrint = () => {
    window.print()
  }

  return (
    <div
      className="fixed inset-0 z-50 flex flex-col bg-[#1A1614]/55 p-0 backdrop-blur-[2px] sm:p-5 print:static print:block print:bg-white print:p-0"
      role="dialog"
      aria-modal="true"
      aria-label="Printable Exam Paper"
    >
      {/* Non-printing Toolbar */}
      <div className="no-print mx-auto flex w-full max-w-4xl flex-wrap items-center justify-between gap-3 rounded-t-xl border border-[#DFD8CE] bg-[#FAF8F5] px-4 py-3">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setMode('paper')}
            className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
              mode === 'paper'
                ? 'bg-[#EA580C] text-white'
                : 'bg-white text-[#5C534C] ring-1 ring-[#DFD8CE] hover:bg-[#F7F4F0]'
            }`}
          >
            Exam paper (A4)
          </button>
          {isStaff && (
            <button
              type="button"
              onClick={() => setMode('marking_scheme')}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                mode === 'marking_scheme'
                  ? 'bg-[#1A1614] text-white'
                  : 'bg-white text-[#5C534C] ring-1 ring-[#DFD8CE] hover:bg-[#F7F4F0]'
              }`}
            >
              Confidential Marking Scheme
            </button>
          )}
        </div>

        <div className="flex items-center gap-2">
          {assessment.attachment_data_url && (
            <a
              href={assessment.attachment_data_url}
              download={assessment.attachment_name || 'exam-paper.pdf'}
              className="sk-btn-secondary !py-1.5 !text-xs"
            >
              <Download className="size-3.5" />
              Download Uploaded File
            </a>
          )}
          <button type="button" onClick={handlePrint} className="sk-btn-primary !py-1.5 !text-xs">
            <Printer className="size-3.5" />
            Print / Save A4 PDF
          </button>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close preview"
            className="rounded-lg p-1.5 text-[#706760] hover:bg-[#EFEAE3]"
          >
            <X className="size-4" />
          </button>
        </div>
      </div>

      {/* Printable A4 Sheet */}
      <div className="print-portrait mx-auto flex-1 overflow-y-auto bg-white sm:w-full sm:max-w-4xl sm:rounded-b-xl sm:border-x sm:border-b sm:border-[#DFD8CE] print:max-w-none print:overflow-visible print:rounded-none print:border-0">
        <div className="p-8 text-[#1A1614] print:p-2">
          {/* KNEC-Style Official Header */}
          <div className="border-b-2 border-[#1A1614] pb-4 text-center">
            {mode === 'marking_scheme' && (
              <div className="mb-2 inline-flex items-center gap-1.5 rounded border border-red-300 bg-red-50 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-red-700">
                <ShieldAlert className="size-3.5" />
                Confidential — Teacher Marking Scheme Only
              </div>
            )}
            <h1 className="text-lg font-extrabold uppercase tracking-wide">{schoolName}</h1>
            {assessment.department_name && (
              <p className="mt-0.5 text-xs font-semibold uppercase tracking-widest text-[#4A423C]">
                {assessment.department_name}
              </p>
            )}
            <p className="mt-1.5 text-sm font-bold uppercase">{assessment.title}</p>
            <div className="mt-2 flex flex-wrap items-center justify-center gap-x-5 gap-y-1 text-xs font-medium">
              <span>
                Subject: <strong>{assessment.subject_name}</strong> ({assessment.subject_code})
              </span>
              {assessment.paper_code && (
                <span>
                  Paper Code: <strong className="font-mono">{assessment.paper_code}</strong>
                </span>
              )}
              {assessment.grade_code && (
                <span>
                  Class: <strong>{assessment.grade_code}</strong>
                </span>
              )}
              <span>
                Time: <strong>{assessment.duration_minutes} Minutes</strong>
              </span>
              <span>
                Total Marks: <strong>{assessment.total_marks}</strong>
              </span>
              {assessment.exam_date && (
                <span>
                  Date: <strong>{assessment.exam_date}</strong>
                </span>
              )}
              {assessment.difficulty_level && (
                <span>
                  Level:{' '}
                  <strong className="capitalize">{assessment.difficulty_level}</strong>
                </span>
              )}
            </div>
            {assessment.covered_topics && assessment.covered_topics.length > 0 && (
              <p className="mt-1.5 text-[11px] text-[#4A423C]">
                <strong>Strands / Topics Covered:</strong>{' '}
                {assessment.covered_topics
                  .map((t) => (t.strand_code ? `${t.strand_code} ${t.title}` : t.title))
                  .join(' • ')}
              </p>
            )}
          </div>

          {mode === 'paper' ? (
            <>
              {/* Candidate Particulars Box */}
              <div className="mt-4 grid grid-cols-1 gap-3 rounded border border-[#1A1614] p-3 text-xs sm:grid-cols-2">
                <div className="flex items-end gap-2">
                  <span className="shrink-0 font-bold uppercase">Name:</span>
                  <span className="flex-1 border-b border-dotted border-[#1A1614]" />
                </div>
                <div className="flex items-end gap-2">
                  <span className="shrink-0 font-bold uppercase">Adm No:</span>
                  <span className="flex-1 border-b border-dotted border-[#1A1614]" />
                </div>
                <div className="flex items-end gap-2">
                  <span className="shrink-0 font-bold uppercase">Stream:</span>
                  <span className="flex-1 border-b border-dotted border-[#1A1614]" />
                </div>
                <div className="flex items-end gap-2">
                  <span className="shrink-0 font-bold uppercase">Candidate&apos;s Signature:</span>
                  <span className="flex-1 border-b border-dotted border-[#1A1614]" />
                </div>
              </div>

              {/* KNEC Instructions */}
              <div className="mt-4 text-xs leading-relaxed">
                <p className="font-bold uppercase underline">Instructions to Candidates</p>
                <ol className="mt-1 list-decimal space-y-0.5 pl-5">
                  <li>
                    Write your Name, Admission Number, and Stream in the spaces provided above.
                  </li>
                  <li>
                    Answer <strong>ALL</strong> questions in the spaces provided on this paper.
                  </li>
                  {assessment.instructions && <li>{assessment.instructions}</li>}
                </ol>
              </div>

              {/* FOR EXAMINER'S USE ONLY */}
              <div className="mt-4">
                <p className="text-[11px] font-bold uppercase tracking-wide">
                  For Examiner&apos;s Use Only
                </p>
                <table className="mt-1 w-full border-collapse border border-[#1A1614] text-center text-xs">
                  <thead>
                    <tr className="bg-[#FAF8F5]">
                      <th className="border border-[#1A1614] px-2 py-1 font-semibold">Section</th>
                      <th className="border border-[#1A1614] px-2 py-1 font-semibold">
                        Maximum Score
                      </th>
                      <th className="border border-[#1A1614] px-2 py-1 font-semibold">
                        Candidate&apos;s Score
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td className="border border-[#1A1614] px-2 py-1.5 font-medium">
                        {assessment.questions.length > 0
                          ? `Questions 1 – ${assessment.questions.length}`
                          : 'All Questions'}
                      </td>
                      <td className="border border-[#1A1614] px-2 py-1.5 font-mono font-bold">
                        {assessment.total_marks}
                      </td>
                      <td className="border border-[#1A1614] px-2 py-1.5" />
                    </tr>
                  </tbody>
                </table>
              </div>

              {/* Questions Body */}
              <div className="mt-6 space-y-5">
                {assessment.questions.length > 0 ? (
                  assessment.questions.map((q) => (
                    <div key={q.id} className="break-inside-avoid text-sm">
                      <div className="flex items-start justify-between gap-4">
                        <p className="font-medium text-[#1A1614]">
                          <span className="mr-2 font-bold">{q.question_order}.</span>
                          {q.prompt}
                        </p>
                        <span className="shrink-0 font-mono text-xs font-semibold text-[#5C534C]">
                          ({q.marks} {q.marks === 1 ? 'mk' : 'mks'})
                        </span>
                      </div>

                      {q.question_type === 'mcq' && q.options.length > 0 ? (
                        <div className="mt-2 grid grid-cols-1 gap-1.5 pl-6 text-xs sm:grid-cols-2">
                          {q.options.map((opt) => (
                            <div key={opt.key} className="flex items-baseline gap-2">
                              <span className="font-mono font-bold">{opt.key}.</span>
                              <span>{opt.text}</span>
                            </div>
                          ))}
                        </div>
                      ) : (
                        <div className="mt-3 space-y-4 pl-6">
                          {Array.from({ length: Math.min(6, Math.max(2, Math.ceil(q.marks))) }).map(
                            (_, lineIdx) => (
                              <div
                                key={lineIdx}
                                className="border-b border-dotted border-[#8A7F76]"
                              />
                            ),
                          )}
                        </div>
                      )}
                    </div>
                  ))
                ) : (
                  <div className="rounded-lg border border-dashed border-[#CFC5B9] bg-[#FAF8F5] p-6 text-center text-xs text-[#5C534C]">
                    <p className="font-semibold text-[#1A1614]">
                      External / Uploaded Question Paper
                    </p>
                    <p className="mt-1">
                      {assessment.attachment_name
                        ? `Uploaded paper attached: ${assessment.attachment_name}`
                        : assessment.google_doc_url
                          ? 'Questions are authored in the linked Google Doc.'
                          : 'No typed questions added yet.'}
                    </p>
                  </div>
                )}
              </div>

              <div className="mt-10 border-t border-[#CFC5B9] pt-3 text-center text-[11px] font-semibold uppercase tracking-widest text-[#706760]">
                — This is the last printed page —
              </div>
            </>
          ) : (
            /* Confidential Marking Scheme View */
            <div className="mt-5 space-y-5">
              {assessment.marking_scheme_markdown && (
                <div className="rounded-lg border border-[#E6DFD6] bg-[#FAF8F5] p-4">
                  <h3 className="text-xs font-bold uppercase tracking-wide text-[#C2410C]">
                    Examiner Notes &amp; Marking Rubric
                  </h3>
                  <pre className="mt-2 whitespace-pre-wrap font-sans text-xs leading-relaxed text-[#2E2824]">
                    {assessment.marking_scheme_markdown}
                  </pre>
                </div>
              )}

              {assessment.questions.length > 0 && (
                <table className="w-full border-collapse border border-[#1A1614] text-left text-xs">
                  <thead>
                    <tr className="bg-[#FAF8F5]">
                      <th className="w-12 border border-[#1A1614] px-2.5 py-2 font-bold">Q#</th>
                      <th className="border border-[#1A1614] px-2.5 py-2 font-bold">
                        Expected Answer / Working
                      </th>
                      <th className="w-20 border border-[#1A1614] px-2.5 py-2 text-center font-bold">
                        Marks
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {assessment.questions.map((q) => (
                      <tr key={q.id} className="align-top">
                        <td className="border border-[#1A1614] px-2.5 py-2 font-mono font-bold">
                          {q.question_order}
                        </td>
                        <td className="border border-[#1A1614] px-2.5 py-2">
                          <p className="font-medium text-[#1A1614]">{q.prompt}</p>
                          {q.correct_option && (
                            <p className="mt-1 font-semibold text-emerald-800">
                              Correct Option: {q.correct_option}
                            </p>
                          )}
                          {q.explanation && (
                            <p className="mt-1 text-[#4A423C]">{q.explanation}</p>
                          )}
                        </td>
                        <td className="border border-[#1A1614] px-2.5 py-2 text-center font-mono font-bold">
                          {q.marks}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
