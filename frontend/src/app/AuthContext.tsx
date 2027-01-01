import { useQueryClient } from '@tanstack/react-query'
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'

import { apiRequest, setAccessToken, setActiveSchoolId } from '../lib/api'
import type { AuthResponse, MembershipSummary, UserProfile } from '../lib/types'

const STORAGE_SCHOOL_KEY = 'smartskuli_active_school_id'

interface AuthContextValue {
  user: UserProfile | null
  memberships: MembershipSummary[]
  activeSchoolId: string | null
  activeMembership: MembershipSummary | null
  isBootstrapping: boolean
  login: (email: string, password: string) => Promise<void>
  logout: () => Promise<void>
  switchSchool: (schoolId: string) => void
  refreshProfile: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)

function resolveInitialSchool(memberships: MembershipSummary[]): string | null {
  if (memberships.length === 0) return null
  const saved = sessionStorage.getItem(STORAGE_SCHOOL_KEY)
  if (saved && memberships.some((m) => m.school_id === saved)) {
    return saved
  }
  return memberships[0].school_id
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [user, setUser] = useState<UserProfile | null>(null)
  const [memberships, setMemberships] = useState<MembershipSummary[]>([])
  const [activeSchool, setActiveSchool] = useState<string | null>(null)
  const [isBootstrapping, setIsBootstrapping] = useState(true)

  const applySession = useCallback((data: AuthResponse) => {
    setAccessToken(data.access_token)
    setUser(data.user)
    setMemberships(data.memberships)
    const nextSchoolId = resolveInitialSchool(data.memberships)
    setActiveSchool(nextSchoolId)
    setActiveSchoolId(nextSchoolId)
    if (nextSchoolId) {
      sessionStorage.setItem(STORAGE_SCHOOL_KEY, nextSchoolId)
    } else {
      sessionStorage.removeItem(STORAGE_SCHOOL_KEY)
    }
  }, [])

  // Attempt silent session restore on app load using the HttpOnly refresh cookie
  useEffect(() => {
    let mounted = true
    ;(async () => {
      try {
        const data = await apiRequest<AuthResponse>('/api/v1/auth/refresh', {
          method: 'POST',
          skipAuthRefresh: true,
        })
        if (mounted) {
          applySession(data)
        }
      } catch {
        if (mounted) {
          setAccessToken(null)
          setActiveSchoolId(null)
        }
      } finally {
        if (mounted) {
          setIsBootstrapping(false)
        }
      }
    })()
    return () => {
      mounted = false
    }
  }, [applySession])

  const login = useCallback(
    async (identifier: string, password: string) => {
      const data = await apiRequest<AuthResponse>('/api/v1/auth/login', {
        method: 'POST',
        body: { identifier, password },
        skipAuthRefresh: true,
      })
      applySession(data)
      queryClient.clear()
    },
    [applySession, queryClient],
  )

  const logout = useCallback(async () => {
    try {
      await apiRequest<void>('/api/v1/auth/logout', {
        method: 'POST',
        skipAuthRefresh: true,
      })
    } finally {
      setAccessToken(null)
      setActiveSchoolId(null)
      sessionStorage.removeItem(STORAGE_SCHOOL_KEY)
      setUser(null)
      setMemberships([])
      setActiveSchool(null)
      queryClient.clear()
    }
  }, [queryClient])

  const switchSchool = useCallback(
    (schoolId: string) => {
      setActiveSchool(schoolId)
      setActiveSchoolId(schoolId)
      sessionStorage.setItem(STORAGE_SCHOOL_KEY, schoolId)
      // Wipe cached tenant data from the previous school immediately
      queryClient.invalidateQueries()
    },
    [queryClient],
  )

  const refreshProfile = useCallback(async () => {
    const data = await apiRequest<{ user: UserProfile; memberships: MembershipSummary[] }>(
      '/api/v1/auth/me',
    )
    setUser(data.user)
    setMemberships(data.memberships)
    if (!activeSchool && data.memberships.length > 0) {
      const firstId = data.memberships[0].school_id
      setActiveSchool(firstId)
      setActiveSchoolId(firstId)
      sessionStorage.setItem(STORAGE_SCHOOL_KEY, firstId)
    }
  }, [activeSchool])

  const activeMembership = useMemo(
    () => memberships.find((m) => m.school_id === activeSchool) ?? null,
    [memberships, activeSchool],
  )

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      memberships,
      activeSchoolId: activeSchool,
      activeMembership,
      isBootstrapping,
      login,
      logout,
      switchSchool,
      refreshProfile,
    }),
    [
      user,
      memberships,
      activeSchool,
      activeMembership,
      isBootstrapping,
      login,
      logout,
      switchSchool,
      refreshProfile,
    ],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) {
    throw new Error('useAuth must be used inside <AuthProvider>')
  }
  return ctx
}
