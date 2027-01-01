import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useState } from 'react'

import { apiRequest } from './api'
import {
  isNetworkError,
  listQueuedMutations,
  removeQueuedMutation,
  type QueuedMutation,
} from './offlineStore'

export function useOfflineSync(schoolId: string | null) {
  const queryClient = useQueryClient()
  const [isOnline, setIsOnline] = useState(() =>
    typeof navigator !== 'undefined' ? navigator.onLine : true,
  )
  const [pending, setPending] = useState<QueuedMutation[]>([])
  const [isSyncing, setIsSyncing] = useState(false)

  const refreshQueue = useCallback(async () => {
    const items = await listQueuedMutations(schoolId)
    setPending(items)
  }, [schoolId])

  const syncNow = useCallback(async () => {
    if (!schoolId || !navigator.onLine) return
    const items = await listQueuedMutations(schoolId)
    if (items.length === 0) return

    setIsSyncing(true)
    let syncedAny = false
    try {
      for (const item of items) {
        try {
          await apiRequest(item.endpoint, {
            method: item.method,
            requireSchool: true,
            body: item.body,
          })
          await removeQueuedMutation(item.id)
          syncedAny = true
        } catch (err) {
          if (isNetworkError(err)) {
            break
          }
          // Non-network server error (e.g. validation) — drop poison pill after failing so queue isn't stuck
          await removeQueuedMutation(item.id)
        }
      }
    } finally {
      setIsSyncing(false)
      await refreshQueue()
      if (syncedAny) {
        queryClient.invalidateQueries({ queryKey: ['students', schoolId] })
        queryClient.invalidateQueries({ queryKey: ['student-dossier', schoolId] })
        queryClient.invalidateQueries({ queryKey: ['school-overview', schoolId] })
      }
    }
  }, [schoolId, queryClient, refreshQueue])

  useEffect(() => {
    void refreshQueue()
  }, [refreshQueue])

  useEffect(() => {
    const onOnline = () => {
      setIsOnline(true)
      void syncNow()
    }
    const onOffline = () => setIsOnline(false)
    const onQueueChanged = () => {
      void refreshQueue()
    }

    window.addEventListener('online', onOnline)
    window.addEventListener('offline', onOffline)
    window.addEventListener('smartskuli-queue-changed', onQueueChanged)
    return () => {
      window.removeEventListener('online', onOnline)
      window.removeEventListener('offline', onOffline)
      window.removeEventListener('smartskuli-queue-changed', onQueueChanged)
    }
  }, [syncNow, refreshQueue])

  return {
    isOnline,
    pending,
    pendingCount: pending.length,
    isSyncing,
    syncNow,
  }
}
