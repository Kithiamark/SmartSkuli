/**
 * Typed HTTP client for SmartSkuli API.
 *
 * Security & Tenancy Design:
 * - Access token is stored ONLY in module memory (never localStorage) to reduce XSS risk.
 * - Refresh token lives in an HttpOnly cookie managed by FastAPI (`/api/v1/auth/refresh`).
 * - Active school ID is attached automatically via the `X-School-Id` header.
 */

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? ''

let inMemoryAccessToken: string | null = null
let activeSchoolId: string | null = null

export function setAccessToken(token: string | null): void {
  inMemoryAccessToken = token
}

export function getAccessToken(): string | null {
  return inMemoryAccessToken
}

export function setActiveSchoolId(schoolId: string | null): void {
  activeSchoolId = schoolId
}

export function getActiveSchoolId(): string | null {
  return activeSchoolId
}

export class ApiError extends Error {
  status: number
  detail: string

  constructor(status: number, detail: string) {
    super(detail)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
  }
}

interface RequestOptions extends Omit<RequestInit, 'body'> {
  body?: unknown
  requireSchool?: boolean
  skipAuthRefresh?: boolean
}

async function refreshAccessToken(): Promise<string | null> {
  const res = await fetch(`${API_BASE}/api/v1/auth/refresh`, {
    method: 'POST',
    credentials: 'include',
  })
  if (!res.ok) {
    inMemoryAccessToken = null
    return null
  }
  const data = (await res.json()) as { access_token: string }
  inMemoryAccessToken = data.access_token
  return data.access_token
}

export async function apiRequest<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const { body, headers, requireSchool = false, skipAuthRefresh = false, ...rest } = options

  const buildHeaders = (token: string | null): HeadersInit => {
    const h: Record<string, string> = {
      ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
      ...(headers as Record<string, string> | undefined),
    }
    if (token) {
      h['Authorization'] = `Bearer ${token}`
    }
    if (activeSchoolId) {
      h['X-School-Id'] = activeSchoolId
    } else if (requireSchool) {
      throw new ApiError(400, 'Please select a school first.')
    }
    return h
  }

  const execute = (token: string | null) =>
    fetch(`${API_BASE}${path}`, {
      ...rest,
      credentials: 'include',
      headers: buildHeaders(token),
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })

  let response = await execute(inMemoryAccessToken)

  // Transparently refresh access token once on 401
  if (response.status === 401 && !skipAuthRefresh) {
    const newToken = await refreshAccessToken()
    if (newToken) {
      response = await execute(newToken)
    }
  }

  if (response.status === 204) {
    return undefined as T
  }

  if (!response.ok) {
    let detail = `Request failed (${response.status})`
    try {
      const errBody = (await response.json()) as { detail?: string }
      if (errBody.detail) detail = errBody.detail
    } catch {
      // Fallback to generic status message
    }
    throw new ApiError(response.status, detail)
  }

  return (await response.json()) as T
}
