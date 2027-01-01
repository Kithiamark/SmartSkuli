import { Printer, Save } from 'lucide-react'
import { useEffect, useState } from 'react'

import { apiRequest } from '../../lib/api'
import type { StudentReportCardOut } from '../../lib/types'

interface Props {
  report: StudentReportCardOut
  canEditRemarks: boolean
  onUpdated: (updated: StudentReportCardOut) => void
}

const CBC_COMPETENCY_LEVELS = ['EE1', 'EE2', 'ME1', 'ME2', 'AE1', 'AE2', 'BE1', 'BE2']

export function ReportCardView({ report, canEditRemarks, onUpdated }: Props) {
  const [teacherRemark, setTeacherRemark] = useState(report.class_teacher_remark ?? '')
  const [principalRemark, setPrincipalRemark] = useState(report.principal_remark ?? '')
  const [competencies, setCompetencies] = useState<Record<string, string>>(report.competencies ?? {})
  const [saving, setSaving] = useState(false)
  const [savedMsg, setSavedMsg] = useState<string | null>(null)

  useEffect(() => {
    setTeacherRemark(report.class_teacher_remark ?? '')
    setPrincipalRemark(report.principal_remark ?? '')
    setCompetencies(report.competencies ?? {})
    setSavedMsg(null)
  }, [report.student_id, report.term_id, report.class_teacher_remark, report.principal_remark, report.competencies])

  async function handleSaveRemarks() {
    setSaving(true)
    setSavedMsg(null)
    try {
      const updated = await apiRequest<StudentReportCardOut>(
        `/api/v1/grading/report-card/${report.student_id}/remarks`,
        {
          method: 'PUT',
          requireSchool: true,
          body: {
            term_id: report.term_id,
            class_teacher_remark: teacherRemark,
            principal_remark: principalRemark,
            competencies,
          },
        },
      )
      onUpdated(updated)
      setSavedMsg('Remarks & competencies saved to report card.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="space-y-4">
      {/* Action Strip (non-printing) */}
      <div className="no-print flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-[#706760]">
          Official Kenyan Termly Report Form · ready for A4 print or PDF export.
        </p>
        <div className="flex items-center gap-2">
          {savedMsg && <span className="text-xs font-medium text-emerald-700">{savedMsg}</span>}
          <button
            type="button"
            onClick={() => window.print()}
            className="sk-btn-primary !py-1.5 !text-xs"
          >
            <Printer className="size-3.5" />
            Print / Save PDF Report Card
          </button>
        </div>
      </div>

      {/* Official Printable Report Sheet */}
      <div className="print-portrait rounded-xl border border-[#DFD8CE] bg-white p-6 text-[#1A1614] shadow-xs sm:p-8 print:rounded-none print:border-0 print:p-2 print:shadow-none">
        {/* School Letterhead */}
        <div className="flex items-start justify-between gap-4 border-b-2 border-[#1A1614] pb-4">
          <div>
            <p className="font-mono text-[10px] font-bold uppercase tracking-widest text-[#C2410C]">
              Official Academic Progress Report
            </p>
            <h2 className="mt-0.5 text-xl font-extrabold uppercase tracking-tight">
              {report.school_name}
            </h2>
            <p className="mt-0.5 text-xs text-[#5C534C]">
              {report.academic_year_name} Academic Year · {report.term_name} ·{' '}
              <span className="uppercase">{report.curriculum_preset}</span> Curriculum
              {report.school_motto_or_county ? ` · ${report.school_motto_or_county}` : ''}
            </p>
          </div>

          {/* Student Passport Photo */}
          {report.photo_url ? (
            <img
              src={report.photo_url}
              alt={report.full_name}
              className="size-20 shrink-0 rounded-lg border border-[#D9CFC3] object-cover"
            />
          ) : (
            <div className="flex size-20 shrink-0 items-center justify-center rounded-lg border border-[#D9CFC3] bg-[#FFF4EC] text-lg font-bold text-[#C2410C]">
              {report.full_name
                .split(' ')
                .slice(0, 2)
                .map((p) => p[0])
                .join('')}
            </div>
          )}
        </div>

        {/* Learner Particulars + Term Summary Strip */}
        <div className="mt-4 grid grid-cols-2 gap-3 rounded-lg border border-[#E6DFD6] bg-[#FAF8F5] p-3.5 text-xs sm:grid-cols-4">
          <div>
            <p className="text-[10px] font-semibold uppercase text-[#8A7F76]">Student Name</p>
            <p className="mt-0.5 font-bold text-[#1A1614]">{report.full_name}</p>
          </div>
          <div>
            <p className="text-[10px] font-semibold uppercase text-[#8A7F76]">Admission No</p>
            <p className="mt-0.5 font-mono font-bold text-[#1A1614]">{report.admission_number}</p>
          </div>
          <div>
            <p className="text-[10px] font-semibold uppercase text-[#8A7F76]">Class / Stream</p>
            <p className="mt-0.5 font-semibold text-[#1A1614]">{report.stream_label ?? '—'}</p>
          </div>
          <div>
            <p className="text-[10px] font-semibold uppercase text-[#8A7F76]">Class Teacher</p>
            <p className="mt-0.5 font-semibold text-[#1A1614]">
              {report.class_teacher_name ?? '—'}
            </p>
          </div>
          {report.nemis_upi && (
            <div>
              <p className="text-[10px] font-semibold uppercase text-[#8A7F76]">KEMIS UPI</p>
              <p className="mt-0.5 font-mono text-[#1A1614]">{report.nemis_upi}</p>
            </div>
          )}
          <div>
            <p className="text-[10px] font-semibold uppercase text-[#8A7F76]">Boarding</p>
            <p className="mt-0.5 capitalize text-[#1A1614]">{report.boarding_status}</p>
          </div>
          <div>
            <p className="text-[10px] font-semibold uppercase text-[#8A7F76]">Attendance</p>
            <p className="mt-0.5 text-[#1A1614]">
              {report.attendance.present_days} present · {report.attendance.absent_days} absent ·{' '}
              {report.attendance.late_days} late
            </p>
          </div>
          <div>
            <p className="text-[10px] font-semibold uppercase text-[#8A7F76]">Conduct</p>
            <p className="mt-0.5 text-[#1A1614]">
              {report.discipline.commendations} commend. · {report.discipline.incidents} incidents
            </p>
          </div>
        </div>

        {/* Performance KPIs */}
        <div className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-5">
          <div className="rounded-lg border border-[#E6DFD6] p-3 text-center">
            <p className="text-[10px] font-semibold uppercase text-[#8A7F76]">Mean Score</p>
            <p className="mt-0.5 font-mono text-lg font-bold tabular-nums text-[#1A1614]">
              {report.mean_percentage !== null ? `${report.mean_percentage.toFixed(1)}%` : '—'}
            </p>
          </div>
          <div className="rounded-lg border border-[#E6DFD6] p-3 text-center">
            <p className="text-[10px] font-semibold uppercase text-[#8A7F76]">Mean Points</p>
            <p className="mt-0.5 font-mono text-lg font-bold tabular-nums text-[#1A1614]">
              {report.mean_points !== null ? report.mean_points.toFixed(2) : '—'}
            </p>
          </div>
          <div className="rounded-lg border border-[#FDBA74] bg-[#FFF4EC] p-3 text-center">
            <p className="text-[10px] font-semibold uppercase text-[#C2410C]">Mean Grade</p>
            <p className="mt-0.5 font-mono text-lg font-extrabold text-[#C2410C]">
              {report.mean_grade ?? '—'}
            </p>
          </div>
          <div className="rounded-lg border border-[#E6DFD6] p-3 text-center">
            <p className="text-[10px] font-semibold uppercase text-[#8A7F76]">Stream Position</p>
            <p className="mt-0.5 font-mono text-lg font-bold tabular-nums text-[#1A1614]">
              {report.stream_rank ? `${report.stream_rank} / ${report.stream_size}` : '—'}
            </p>
          </div>
          <div className="rounded-lg border border-[#E6DFD6] p-3 text-center">
            <p className="text-[10px] font-semibold uppercase text-[#8A7F76]">Deviation (Pts)</p>
            <p
              className={`mt-0.5 font-mono text-lg font-bold tabular-nums ${
                report.deviation === null
                  ? 'text-[#706760]'
                  : report.deviation >= 0
                    ? 'text-emerald-700'
                    : 'text-rose-700'
              }`}
            >
              {report.deviation !== null
                ? `${report.deviation >= 0 ? '+' : ''}${report.deviation.toFixed(2)}`
                : '—'}
            </p>
          </div>
        </div>

        {/* Subject Performance Table */}
        <div className="mt-5 overflow-x-auto">
          <table className="w-full border-collapse border border-[#D9CFC3] text-left text-xs">
            <thead>
              <tr className="bg-[#FAF8F5] text-[11px] font-semibold text-[#4A423C]">
                <th className="border border-[#D9CFC3] px-2.5 py-2">Subject / Learning Area</th>
                {report.exam_columns.map((col) => (
                  <th
                    key={col.exam_cycle_id}
                    className="border border-[#D9CFC3] px-2 py-2 text-right font-mono"
                  >
                    {col.name}
                    <span className="block text-[9px] font-normal text-[#8A7F76]">
                      ({col.weight_percent}%)
                    </span>
                  </th>
                ))}
                <th className="border border-[#D9CFC3] bg-[#FFF4EC] px-2.5 py-2 text-right font-bold text-[#C2410C]">
                  Final %
                </th>
                <th className="border border-[#D9CFC3] px-2 py-2 text-center font-bold">Grade</th>
                <th className="border border-[#D9CFC3] px-2 py-2 text-center font-bold">Pts</th>
                <th className="border border-[#D9CFC3] px-2.5 py-2">Subject Teacher Remark</th>
              </tr>
            </thead>
            <tbody>
              {report.subjects.map((subj) => (
                <tr key={subj.subject_id} className="even:bg-[#FCFBF9]">
                  <td className="border border-[#D9CFC3] px-2.5 py-2">
                    <span className="font-semibold text-[#1A1614]">{subj.subject_name}</span>
                    <span className="ml-1.5 font-mono text-[10px] text-[#8A7F76]">
                      {subj.subject_code}
                    </span>
                  </td>
                  {report.exam_columns.map((col) => {
                    const val = subj.exam_percentages[col.exam_cycle_id]
                    return (
                      <td
                        key={col.exam_cycle_id}
                        className="border border-[#D9CFC3] px-2 py-2 text-right font-mono tabular-nums"
                      >
                        {val !== null && val !== undefined ? `${val.toFixed(0)}%` : '—'}
                      </td>
                    )
                  })}
                  <td className="border border-[#D9CFC3] bg-[#FFF4EC]/50 px-2.5 py-2 text-right font-mono font-bold tabular-nums text-[#C2410C]">
                    {subj.weighted_percentage !== null ? `${subj.weighted_percentage.toFixed(1)}%` : '—'}
                  </td>
                  <td className="border border-[#D9CFC3] px-2 py-2 text-center font-mono font-bold">
                    {subj.grade_label ?? '—'}
                  </td>
                  <td className="border border-[#D9CFC3] px-2 py-2 text-center font-mono tabular-nums">
                    {subj.points !== null ? subj.points : '—'}
                  </td>
                  <td className="border border-[#D9CFC3] px-2.5 py-2 text-[11px] text-[#4A423C]">
                    {subj.remark ?? '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* CBC Core Competencies (shown for CBC schools) */}
        {Object.keys(competencies).length > 0 && (
          <div className="mt-5">
            <h3 className="text-xs font-bold uppercase tracking-wide text-[#4A423C]">
              CBC Core Competencies Assessment
            </h3>
            <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-3">
              {Object.entries(competencies).map(([compName, rating]) => (
                <div
                  key={compName}
                  className="flex items-center justify-between gap-2 rounded border border-[#E6DFD6] px-2.5 py-1.5 text-xs"
                >
                  <span className="text-[#2E2824]">{compName}</span>
                  {canEditRemarks ? (
                    <select
                      value={rating}
                      onChange={(e) =>
                        setCompetencies((prev) => ({ ...prev, [compName]: e.target.value }))
                      }
                      className="rounded border border-[#D9CFC3] bg-white px-1.5 py-0.5 font-mono text-[11px] font-bold text-[#C2410C]"
                    >
                      {CBC_COMPETENCY_LEVELS.map((lvl) => (
                        <option key={lvl} value={lvl}>
                          {lvl}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <span className="font-mono text-[11px] font-bold text-[#C2410C]">{rating}</span>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Teacher & Principal Remarks */}
        <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="rounded-lg border border-[#E6DFD6] p-3">
            <p className="text-[11px] font-bold uppercase text-[#5C534C]">
              Class Teacher&apos;s Remarks
            </p>
            {canEditRemarks ? (
              <textarea
                rows={2}
                value={teacherRemark}
                onChange={(e) => setTeacherRemark(e.target.value)}
                placeholder="Write constructive termly remarks for parents..."
                className="sk-input no-print mt-1.5 w-full text-xs"
              />
            ) : null}
            <p
              className={`mt-1.5 text-xs leading-relaxed text-[#2E2824] ${
                canEditRemarks ? 'hidden print:block' : ''
              }`}
            >
              {teacherRemark || 'No remarks recorded yet.'}
            </p>
            <div className="mt-3 flex justify-between border-t border-dotted border-[#CFC5B9] pt-2 text-[10px] text-[#706760]">
              <span>Sign: ____________________</span>
              <span>Name: {report.class_teacher_name ?? 'Class Teacher'}</span>
            </div>
          </div>

          <div className="rounded-lg border border-[#E6DFD6] p-3">
            <p className="text-[11px] font-bold uppercase text-[#5C534C]">
              Principal&apos;s Remarks &amp; Official Stamp
            </p>
            {canEditRemarks ? (
              <textarea
                rows={2}
                value={principalRemark}
                onChange={(e) => setPrincipalRemark(e.target.value)}
                placeholder="Principal's remarks..."
                className="sk-input no-print mt-1.5 w-full text-xs"
              />
            ) : null}
            <p
              className={`mt-1.5 text-xs leading-relaxed text-[#2E2824] ${
                canEditRemarks ? 'hidden print:block' : ''
              }`}
            >
              {principalRemark || '—'}
            </p>
            <div className="mt-3 flex justify-between border-t border-dotted border-[#CFC5B9] pt-2 text-[10px] text-[#706760]">
              <span>Sign &amp; Stamp: ____________________</span>
              <span>Date: {new Date(report.generated_at).toLocaleDateString()}</span>
            </div>
          </div>
        </div>

        {canEditRemarks && (
          <div className="no-print mt-3 flex justify-end">
            <button
              type="button"
              disabled={saving}
              onClick={() => void handleSaveRemarks()}
              className="sk-btn-secondary !py-1.5 !text-xs"
            >
              <Save className="size-3.5 text-[#EA580C]" />
              {saving ? 'Saving Remarks...' : 'Save Remarks & Competencies'}
            </button>
          </div>
        )}

        {/* Official Grading Key */}
        <div className="mt-5 border-t border-[#EBE5DD] pt-3">
          <p className="text-[10px] font-bold uppercase tracking-wider text-[#706760]">
            Grading Key — {report.grading_scheme.name}
          </p>
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            {report.grading_scheme.bands.map((b) => (
              <span
                key={b.grade}
                className="rounded border border-[#E6DFD6] bg-[#FAF8F5] px-2 py-0.5 font-mono text-[10px] text-[#4A423C]"
              >
                <strong>{b.grade}</strong> ({b.min_score}–{Math.round(b.max_score)}% · {b.points}pts)
              </span>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
