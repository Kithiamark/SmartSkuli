/**
 * Zero-dependency IndexedDB offline cache & outbox queue for SmartSkuli.
 *
 * Why IndexedDB instead of localStorage?
 * - localStorage is synchronous (blocks UI on search) and capped at ~5 MB.
 * - IndexedDB handles thousands of students + 256x256 passport photos cleanly,
 *   enabling instant (<5ms) admission-number search and offline uploads that
 *   appear immediately and auto-sync when connectivity returns.
 */

import type { StudentDossierOut, StudentListItem } from './types'

const DB_NAME = 'smartskuli_offline_v1'
const DB_VERSION = 1

const STORE_ROSTERS = 'rosters'
const STORE_DOSSIERS = 'dossiers'
const STORE_QUEUE = 'mutation_queue'

export type OfflineMutationKind =
  | 'upload_photo'
  | 'toggle_subject'
  | 'post_score'
  | 'log_discipline'
  | 'log_clinic'
  | 'send_message'

export interface QueuedMutation {
  id: string
  schoolId: string
  studentId: string
  kind: OfflineMutationKind
  endpoint: string
  method: 'POST' | 'PUT' | 'PATCH'
  body: unknown
  summary: string
  createdAt: string
}

interface RosterRecord {
  schoolId: string
  items: StudentListItem[]
  updatedAt: string
}

interface DossierRecord {
  key: string // `${schoolId}:${studentId}`
  schoolId: string
  studentId: string
  admissionNumber: string
  dossier: StudentDossierOut
  updatedAt: string
}

function openDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    if (typeof indexedDB === 'undefined') {
      reject(new Error('IndexedDB unavailable'))
      return
    }
    const req = indexedDB.open(DB_NAME, DB_VERSION)
    req.onupgradeneeded = () => {
      const db = req.result
      if (!db.objectStoreNames.contains(STORE_ROSTERS)) {
        db.createObjectStore(STORE_ROSTERS, { keyPath: 'schoolId' })
      }
      if (!db.objectStoreNames.contains(STORE_DOSSIERS)) {
        const store = db.createObjectStore(STORE_DOSSIERS, { keyPath: 'key' })
        store.createIndex('by_school', 'schoolId', { unique: false })
        store.createIndex('by_adm', ['schoolId', 'admissionNumber'], { unique: false })
      }
      if (!db.objectStoreNames.contains(STORE_QUEUE)) {
        const q = db.createObjectStore(STORE_QUEUE, { keyPath: 'id' })
        q.createIndex('by_school', 'schoolId', { unique: false })
      }
    }
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error)
  })
}

export async function saveCachedRoster(schoolId: string, items: StudentListItem[]): Promise<void> {
  try {
    const db = await openDb()
    const tx = db.transaction(STORE_ROSTERS, 'readwrite')
    tx.objectStore(STORE_ROSTERS).put({
      schoolId,
      items,
      updatedAt: new Date().toISOString(),
    } satisfies RosterRecord)
    await new Promise<void>((res, rej) => {
      tx.oncomplete = () => res()
      tx.onerror = () => rej(tx.error)
    })
  } catch {
    // Graceful degradation if storage is blocked in private mode
  }
}

export async function getCachedRoster(schoolId: string): Promise<StudentListItem[]> {
  try {
    const db = await openDb()
    const tx = db.transaction(STORE_ROSTERS, 'readonly')
    const req = tx.objectStore(STORE_ROSTERS).get(schoolId)
    const rec = await new Promise<RosterRecord | undefined>((res, rej) => {
      req.onsuccess = () => res(req.result as RosterRecord | undefined)
      req.onerror = () => rej(req.error)
    })
    return rec?.items ?? []
  } catch {
    return []
  }
}

export async function patchCachedRosterItem(
  schoolId: string,
  studentId: string,
  patch: Partial<StudentListItem>,
): Promise<void> {
  const existing = await getCachedRoster(schoolId)
  if (existing.length === 0) return
  const next = existing.map((item) => (item.id === studentId ? { ...item, ...patch } : item))
  await saveCachedRoster(schoolId, next)
}

export async function saveCachedDossier(
  schoolId: string,
  dossier: StudentDossierOut,
): Promise<void> {
  try {
    const db = await openDb()
    const tx = db.transaction(STORE_DOSSIERS, 'readwrite')
    tx.objectStore(STORE_DOSSIERS).put({
      key: `${schoolId}:${dossier.id}`,
      schoolId,
      studentId: dossier.id,
      admissionNumber: dossier.admission_number.toUpperCase(),
      dossier,
      updatedAt: new Date().toISOString(),
    } satisfies DossierRecord)
    await new Promise<void>((res, rej) => {
      tx.oncomplete = () => res()
      tx.onerror = () => rej(tx.error)
    })
  } catch {
    // ignore
  }
}

export async function getCachedDossier(
  schoolId: string,
  studentId: string,
): Promise<StudentDossierOut | null> {
  try {
    const db = await openDb()
    const tx = db.transaction(STORE_DOSSIERS, 'readonly')
    const req = tx.objectStore(STORE_DOSSIERS).get(`${schoolId}:${studentId}`)
    const rec = await new Promise<DossierRecord | undefined>((res, rej) => {
      req.onsuccess = () => res(req.result as DossierRecord | undefined)
      req.onerror = () => rej(req.error)
    })
    return rec?.dossier ?? null
  } catch {
    return null
  }
}

export async function enqueueOfflineMutation(
  mutation: Omit<QueuedMutation, 'id' | 'createdAt'>,
): Promise<QueuedMutation> {
  const entry: QueuedMutation = {
    ...mutation,
    id: `${Date.now()}-${Math.random().toString(36).slice(2, 9)}`,
    createdAt: new Date().toISOString(),
  }
  const db = await openDb()
  const tx = db.transaction(STORE_QUEUE, 'readwrite')
  tx.objectStore(STORE_QUEUE).put(entry)
  await new Promise<void>((res, rej) => {
    tx.oncomplete = () => res()
    tx.onerror = () => rej(tx.error)
  })
  window.dispatchEvent(new CustomEvent('smartskuli-queue-changed'))
  return entry
}

export async function listQueuedMutations(schoolId?: string | null): Promise<QueuedMutation[]> {
  try {
    const db = await openDb()
    const tx = db.transaction(STORE_QUEUE, 'readonly')
    const store = tx.objectStore(STORE_QUEUE)
    const req = schoolId ? store.index('by_school').getAll(schoolId) : store.getAll()
    const items = await new Promise<QueuedMutation[]>((res, rej) => {
      req.onsuccess = () => res((req.result as QueuedMutation[]) ?? [])
      req.onerror = () => rej(req.error)
    })
    return items.sort((a, b) => a.createdAt.localeCompare(b.createdAt))
  } catch {
    return []
  }
}

export async function removeQueuedMutation(id: string): Promise<void> {
  const db = await openDb()
  const tx = db.transaction(STORE_QUEUE, 'readwrite')
  tx.objectStore(STORE_QUEUE).delete(id)
  await new Promise<void>((res, rej) => {
    tx.oncomplete = () => res()
    tx.onerror = () => rej(tx.error)
  })
  window.dispatchEvent(new CustomEvent('smartskuli-queue-changed'))
}

/**
 * Resize any picked passport photo file into a crisp 280x280 JPEG data URL (~20-35 KB)
 * so it uploads fast on Kenyan mobile networks and works 100% offline in IndexedDB.
 */
export function resizePassportPhoto(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onerror = () => reject(new Error('Could not read photo file'))
    reader.onload = () => {
      const img = new Image()
      img.onerror = () => reject(new Error('Unsupported image format'))
      img.onload = () => {
        const size = 280
        const canvas = document.createElement('canvas')
        canvas.width = size
        canvas.height = size
        const ctx = canvas.getContext('2d')
        if (!ctx) {
          reject(new Error('Canvas unavailable'))
          return
        }
        // Center-crop square passport portrait
        const minDim = Math.min(img.width, img.height)
        const sx = (img.width - minDim) / 2
        const sy = (img.height - minDim) / 2
        ctx.fillStyle = '#FFFFFF'
        ctx.fillRect(0, 0, size, size)
        ctx.drawImage(img, sx, sy, minDim, minDim, 0, 0, size, size)
        resolve(canvas.toDataURL('image/jpeg', 0.82))
      }
      img.src = String(reader.result)
    }
    reader.readAsDataURL(file)
  })
}

export function isNetworkError(err: unknown): boolean {
  if (!navigator.onLine) return true
  if (err instanceof TypeError) return true
  if (err instanceof Error && /network|fetch|offline|failed to fetch/i.test(err.message)) {
    return true
  }
  return false
}
