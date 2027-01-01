import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Bell, CheckCheck } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { useAuth } from '../app/AuthContext'
import { apiRequest } from '../lib/api'
import type { NotificationFeedOut } from '../lib/types'

export function NotificationBell() {
  const { activeSchoolId } = useAuth()
  const queryClient = useQueryClient()
  const [open, setOpen] = useState(false)
  const containerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const handleClickOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false)
      }
    }
    const handleEsc = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', handleClickOutside)
    document.addEventListener('keydown', handleEsc)
    return () => {
      document.removeEventListener('mousedown', handleClickOutside)
      document.removeEventListener('keydown', handleEsc)
    }
  }, [open])

  const feedQuery = useQuery({
    queryKey: ['notifications', activeSchoolId],
    queryFn: () => apiRequest<NotificationFeedOut>('/api/v1/notifications', { requireSchool: true }),
    enabled: Boolean(activeSchoolId),
    refetchInterval: 30_000,
  })

  const markReadMutation = useMutation({
    mutationFn: (id: string) =>
      apiRequest(`/api/v1/notifications/${id}/read`, { method: 'PATCH', requireSchool: true }),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ['notifications', activeSchoolId] }),
  })

  const markAllMutation = useMutation({
    mutationFn: () =>
      apiRequest('/api/v1/notifications/read-all', { method: 'POST', requireSchool: true }),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ['notifications', activeSchoolId] }),
  })

  if (!activeSchoolId) return null

  const unread = feedQuery.data?.unread_count ?? 0
  const items = feedQuery.data?.items ?? []

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        aria-expanded={open}
        aria-haspopup="dialog"
        aria-label={`Notifications (${unread} unread)`}
        className={`relative flex size-8 items-center justify-center rounded-lg transition ${
          open
            ? 'bg-[#FFF4EC] text-[#C2410C]'
            : 'text-[#6B615A] hover:bg-[#F7F4F0] hover:text-[#1A1614]'
        }`}
      >
        <Bell className="size-[17px]" aria-hidden="true" />
        {unread > 0 && (
          <span className="absolute top-1.5 right-1.5 flex size-2 rounded-full bg-[#EA580C] ring-2 ring-white" />
        )}
      </button>

      {open && (
        <div
          role="dialog"
          aria-label="Notifications"
          className="absolute right-0 z-30 mt-2 w-80 overflow-hidden rounded-xl border border-[#E6DFD6] bg-white shadow-[0_12px_32px_-8px_rgba(26,22,20,0.12)] sm:w-96"
        >
          <div className="flex items-center justify-between border-b border-[#EFEAE3] px-4 py-3">
            <div className="flex items-center gap-2">
              <p className="text-[13px] font-semibold text-[#1A1614]">Inbox</p>
              {unread > 0 && (
                <span className="rounded-full bg-[#FFF4EC] px-2 py-0.5 font-mono text-[11px] font-semibold text-[#C2410C]">
                  {unread}
                </span>
              )}
            </div>
            {unread > 0 && (
              <button
                type="button"
                onClick={() => markAllMutation.mutate()}
                className="inline-flex items-center gap-1 text-xs font-medium text-[#EA580C] hover:underline"
              >
                <CheckCheck className="size-3.5" aria-hidden="true" />
                Mark all read
              </button>
            )}
          </div>

          <div className="max-h-80 divide-y divide-[#F2ECE5] overflow-y-auto">
            {items.length === 0 ? (
              <p className="px-4 py-8 text-center text-xs text-[#8A7F76]">
                No notifications yet. Lesson reminders and school alerts show up here.
              </p>
            ) : (
              items.map((n) => (
                <button
                  key={n.id}
                  type="button"
                  onClick={() => {
                    if (!n.is_read) markReadMutation.mutate(n.id)
                  }}
                  className={`block w-full px-4 py-3 text-left transition hover:bg-[#FAF8F5] ${
                    n.is_read ? 'bg-white' : 'bg-[#FFF9F4]'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <p className="text-xs font-semibold text-[#1A1614]">{n.title}</p>
                    {!n.is_read && (
                      <span className="mt-1 size-1.5 shrink-0 rounded-full bg-[#EA580C]" />
                    )}
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-[#706760]">{n.body}</p>
                </button>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  )
}
