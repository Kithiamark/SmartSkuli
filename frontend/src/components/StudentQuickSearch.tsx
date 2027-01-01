import { useQuery } from '@tanstack/react-query'
import { CloudOff, RefreshCw, Search } from 'lucide-react'
import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react'
import { useNavigate } from 'react-router-dom'

import { useAuth } from '../app/AuthContext'
import { apiRequest } from '../lib/api'
import { getCachedRoster, saveCachedRoster } from '../lib/offlineStore'
import type { StudentListItem } from '../lib/types'
import { useOfflineSync } from '../lib/useOfflineSync'

export function StudentQuickSearch() {
  const { activeSchoolId } = useAuth()
  const navigate = useNavigate()
  const { isOnline, pendingCount, isSyncing, syncNow } = useOfflineSync(activeSchoolId)

  const [query, setQuery] = useState('')
  const [open, setOpen] = useState(false)
  const [cachedRoster, setCachedRoster] = useState<StudentListItem[]>([])
  const containerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!activeSchoolId) {
      setCachedRoster([])
      return
    }
    let mounted = true
    void getCachedRoster(activeSchoolId).then((items) => {
      if (mounted) setCachedRoster(items)
    })
    return () => {
      mounted = false
    }
  }, [activeSchoolId])

  const rosterQuery = useQuery({
    queryKey: ['students-roster-cache', activeSchoolId],
    queryFn: async () => {
      if (!activeSchoolId) return []
      try {
        const fresh = await apiRequest<StudentListItem[]>('/api/v1/students', {
          requireSchool: true,
        })
        await saveCachedRoster(activeSchoolId, fresh)
        setCachedRoster(fresh)
        return fresh
      } catch {
        return getCachedRoster(activeSchoolId)
      }
    },
    enabled: Boolean(activeSchoolId),
    staleTime: 30_000,
  })

  const students = rosterQuery.data && rosterQuery.data.length > 0 ? rosterQuery.data : cachedRoster

  const matches = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return []
    return students
      .filter((s) => {
        const hay = [
          s.admission_number,
          s.full_name,
          s.nemis_upi ?? '',
          s.current_stream_label ?? '',
          s.guardian_summary ?? '',
        ]
          .join(' ')
          .toLowerCase()
        return hay.includes(q)
      })
      .slice(0, 7)
  }, [students, query])

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false)
      }
    }
    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [])

  function openStudent(id: string) {
    setOpen(false)
    setQuery('')
    navigate(`/students/${id}`)
  }

  function handleKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === 'Escape') {
      setOpen(false)
      return
    }
    if (e.key === 'Enter' && query.trim()) {
      e.preventDefault()
      const exactAdm = students.find(
        (s) => s.admission_number.toLowerCase() === query.trim().toLowerCase(),
      )
      const target = exactAdm ?? matches[0]
      if (target) {
        openStudent(target.id)
      }
    }
  }

  if (!activeSchoolId) return null

  return (
    <div className="flex items-center gap-2">
      <div ref={containerRef} className="relative hidden w-64 lg:block xl:w-80">
        <Search
          className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-[#9A9087]"
          aria-hidden="true"
        />
        <input
          type="search"
          value={query}
          onFocus={() => setOpen(true)}
          onChange={(e) => {
            setQuery(e.target.value)
            setOpen(true)
          }}
          onKeyDown={handleKeyDown}
          placeholder="Search admission no. or learner"
          aria-label="Search learner by admission number or name"
          className="w-full rounded-lg border border-[#E6DFD6] bg-[#FAF8F5] py-1.5 pr-3 pl-8 text-xs text-[#1A1614] placeholder:text-[#9A9087] transition focus:border-[#EA580C] focus:bg-white focus:outline-none"
        />

        {open && query.trim().length > 0 && (
          <div className="absolute right-0 left-0 z-40 mt-1.5 overflow-hidden rounded-xl border border-[#E6DFD6] bg-white shadow-[0_14px_30px_-8px_rgba(26,22,20,0.16)]">
            {matches.length === 0 ? (
              <p className="px-3.5 py-3 text-xs text-[#706760]">
                No learner found for &ldquo;{query.trim()}&rdquo;.
              </p>
            ) : (
              <ul className="divide-y divide-[#F2ECE5]">
                {matches.map((s) => {
                  const hasRealPhoto =
                    Boolean(s.photo_url) && !s.photo_url?.startsWith('data:image/svg+xml')
                  return (
                    <li key={s.id}>
                      <button
                        type="button"
                        onClick={() => openStudent(s.id)}
                        className="flex w-full items-center gap-2.5 px-3 py-2 text-left transition hover:bg-[#FAF8F5]"
                      >
                        {hasRealPhoto ? (
                          <img
                            src={s.photo_url!}
                            alt={s.full_name}
                            className="size-8 shrink-0 rounded-md border border-[#E6DFD6] object-cover"
                          />
                        ) : (
                          <span className="flex size-8 shrink-0 items-center justify-center rounded-md bg-[#F2ECE5] text-[11px] font-semibold text-[#4A423C]">
                            {s.first_name[0]}
                            {s.last_name[0]}
                          </span>
                        )}
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-xs font-semibold text-[#1A1614]">
                            {s.full_name}
                          </p>
                          <p className="truncate text-[11px] text-[#706760]">
                            <span className="tabular-nums font-medium text-[#2E2824]">
                              {s.admission_number}
                            </span>
                            {s.current_stream_label ? ` · ${s.current_stream_label}` : ''}
                          </p>
                        </div>
                      </button>
                    </li>
                  )
                })}
              </ul>
            )}
          </div>
        )}
      </div>

      {/* Show offline / pending sync indicator ONLY when offline or syncing pending items */}
      {(!isOnline || pendingCount > 0) && (
        <button
          type="button"
          onClick={() => {
            if (isOnline && pendingCount > 0) void syncNow()
          }}
          title={
            !isOnline
              ? `Offline — ${students.length} learner(s) available locally; edits will sync when back online`
              : `${pendingCount} offline update(s) ready to sync`
          }
          className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-[11px] font-semibold transition ${
            !isOnline
              ? 'border-amber-300 bg-amber-50 text-amber-800'
              : 'border-[#FDBA74] bg-[#FFF4EC] text-[#C2410C] hover:bg-[#FFEDD5]'
          }`}
        >
          {!isOnline ? (
            <>
              <CloudOff className="size-3" aria-hidden="true" />
              Offline{pendingCount > 0 ? ` · ${pendingCount} pending` : ''}
            </>
          ) : (
            <>
              <RefreshCw
                className={`size-3 ${isSyncing ? 'animate-spin' : ''}`}
                aria-hidden="true"
              />
              {isSyncing ? 'Syncing...' : `Sync ${pendingCount} update${pendingCount === 1 ? '' : 's'}`}
            </>
          )}
        </button>
      )}
    </div>
  )
}
